import time
import httpx
import argparse
import anyio
import uvloop
from multiprocessing import Process, Manager
from polyfactory.factories.pydantic_factory import ModelFactory
from pydantic import BaseModel, Field

# --- Pydantic Models and Factory ---

class SampleJSON(BaseModel):
    json_1: str = Field(..., max_length=255)
    json_2: dict[str, str]


class OracleRecord(BaseModel):
    col_1: str = Field(max_length=255, default="NA")
    col_2: SampleJSON = Field(..., description="JSON object with string keys and values")


class OracleRecordFactory(ModelFactory[OracleRecord]):
    __model__ = OracleRecord

# --- Async Worker Logic ---

async def run_async_tasks_in_worker(
    client: httpx.AsyncClient,
    target_url: str,
    requests_per_worker: int,
    batch_size: int,
    results: list,
    concurrency_per_worker: int,
):
    """Runs a set of concurrent async tasks within a single worker process."""
    async with anyio.create_task_group() as tg:
        for _ in range(concurrency_per_worker):
            tg.start_soon(
                send_requests,
                client,
                target_url,
                requests_per_worker // concurrency_per_worker,
                batch_size,
                results,
            )

async def send_requests(
    client: httpx.AsyncClient,
    target_url: str,
    num_requests: int,
    batch_size: int,
    results: list,
):
    """A task that sends a specified number of requests."""
    for _ in range(num_requests):
        json_payload = [
            OracleRecordFactory.build(factory_use_constructors=True).model_dump(mode="json")
            for _ in range(batch_size)
        ]
        start_time = time.monotonic()
        try:
            response = await client.post(target_url, json=json_payload)
            response.raise_for_status()
            latency = time.monotonic() - start_time
            results.append({"success": True, "status_code": response.status_code, "latency": latency})
        except httpx.HTTPStatusError as e:
            latency = time.monotonic() - start_time
            results.append({"success": False, "status_code": e.response.status_code, "latency": latency, "error": str(e.response.text)})
        except httpx.RequestError as e:
            latency = time.monotonic() - start_time
            results.append({"success": False, "status_code": None, "latency": latency, "error": str(e)})

# --- Process Worker ---

def worker_process(
    base_url: str,
    requests_per_process: int,
    batch_size: int,
    concurrency_per_process: int,
    results: list,
):
    """The target function for each process, running its own event loop."""
    target_url = f"{base_url}/v1/public/template/oracle/bulk-insert"

    async def main():
        async with httpx.AsyncClient(timeout=30.0) as client:
            await run_async_tasks_in_worker(
                client,
                target_url,
                requests_per_process,
                batch_size,
                results,
                concurrency_per_process,
            )

    # Run the async main function with anyio and the uvloop backend
    anyio.run(main, backend="asyncio", backend_options={"use_uvloop": True})

# --- Main Orchestrator ---

def run_performance_test(
    base_url: str,
    num_processes: int,
    total_requests: int,
    batch_size: int,
    concurrency_per_process: int,
):
    """Orchestrates the performance test across multiple processes."""
    if total_requests % num_processes != 0:
        raise ValueError("Total requests must be divisible by the number of processes.")
    requests_per_process = total_requests // num_processes

    with Manager() as manager:
        results = manager.list()
        processes = []

        print(f"Starting test with {num_processes} processes...")
        print(f"Total requests: {total_requests}, Batch size: {batch_size}")
        print(f"Concurrency per process: {concurrency_per_process}")
        print("-" * 30)

        start_time = time.monotonic()

        for _ in range(num_processes):
            p = Process(
                target=worker_process,
                args=(
                    base_url,
                    requests_per_process,
                    batch_size,
                    concurrency_per_process,
                    results,
                ),
            )
            processes.append(p)
            p.start()

        for p in processes:
            p.join()

        total_duration = time.monotonic() - start_time

        # --- Reporting ---
        # Convert manager list to a regular list for processing
        final_results = list(results)
        successful_requests = sum(1 for r in final_results if r["success"])
        failed_requests = len(final_results) - successful_requests
        avg_latency = sum(r["latency"] for r in final_results) / len(final_results) if final_results else 0
        requests_per_second = successful_requests / total_duration if total_duration > 0 else 0

        print("\n--- Test Results ---")
        print(f"Total time: {total_duration:.2f}s")
        print(f"Total requests sent: {len(final_results)}")
        print(f"Successful requests: {successful_requests}")
        print(f"Failed requests: {failed_requests}")
        print(f"Requests per second (RPS): {requests_per_second:.2f}")
        print(f"Average latency: {avg_latency * 1000:.2f}ms")
        if failed_requests > 0:
            print("\n--- Sample Errors ---")
            error_samples = [r for r in final_results if not r["success"]][:5]
            for sample in error_samples:
                print(f"  - Status: {sample.get('status_code')}, Error: {sample.get('error')}")
        print("-" * 20)

def main():
    """Parses command-line arguments and runs the test."""
    parser = argparse.ArgumentParser(description="Multi-process API performance tester.")
    parser.add_argument("--url", type=str, default="http://0.0.0.0:8001", help="Base URL of the API.")
    parser.add_argument("-p", "--processes", type=int, default=4, help="Number of worker processes.")
    parser.add_argument("-c", "--concurrency", type=int, default=10, help="Number of concurrent tasks per process.")
    parser.add_argument("-n", "--requests", type=int, default=1000, help="Total number of requests to send.")
    parser.add_argument("-b", "--batch-size", type=int, default=50, help="Number of records per bulk insert request.")
    args = parser.parse_args()

    # Install uvloop if not present
    try:
        uvloop.install()
    except ImportError:
        print("uvloop not found. For best performance, please install it with 'pip install uvloop'")


    run_performance_test(args.url, args.processes, args.requests, args.batch_size, args.concurrency)


if __name__ == "__main__":
    main()
