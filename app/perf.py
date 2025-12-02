import time
import argparse
import anyio
import httpx
from multiprocessing import Process, Manager
from typing import Any

import uvloop
from pydantic import BaseModel, Field
from polyfactory.factories.pydantic_factory import ModelFactory

# --- Configuration & Data Models ---

class TestConfig(BaseModel):
    """Configuration for the performance test."""
    url: str
    processes: int
    concurrency: int
    requests: int
    batch_size: int

class SampleJSON(BaseModel):
    json_1: str = Field(max_length=255, min_length=1)
    json_2: dict[str, str]

class OracleRecord(BaseModel):
    col_1: str = Field(max_length=255, min_length=1)
    col_2: SampleJSON

class OracleRecordFactory(ModelFactory[OracleRecord]):
    __model__ = OracleRecord

# --- Async Request Logic ---

async def send_single_request(client: httpx.AsyncClient, url: str, payload: list[dict]) -> dict:
    """Sends a single HTTP POST request and captures the result."""
    start_time = time.monotonic()
    try:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        return {
            "success": True,
            "status_code": response.status_code,
            "latency": time.monotonic() - start_time,
        }
    except httpx.HTTPStatusError as e:
        return {
            "success": False,
            "status_code": e.response.status_code,
            "latency": time.monotonic() - start_time,
            "error": e.response.text,
        }
    except httpx.RequestError as e:
        return {
            "success": False,
            "status_code": None,
            "latency": time.monotonic() - start_time,
            "error": str(e),
        }

async def request_sender(
    client: httpx.AsyncClient,
    url: str,
    num_requests: int,
    batch_size: int,
    results: list,
):
    """A task that sends a specified number of requests."""
    for _ in range(num_requests):
        payload = [
            OracleRecordFactory.build().model_dump(mode="json")
            for _ in range(batch_size)
        ]
        result = await send_single_request(client, url, payload)
        results.append(result)

async def run_concurrent_tasks(
    client: httpx.AsyncClient,
    url: str,
    requests_per_worker: int,
    batch_size: int,
    results: list,
    concurrency: int,
):
    """Runs a set of concurrent async tasks within a single worker process."""
    requests_per_task = requests_per_worker // concurrency
    async with anyio.create_task_group() as tg:
        for _ in range(concurrency):
            tg.start_soon(request_sender, client, url, requests_per_task, batch_size, results)

# --- Process Worker ---

def worker_process(
    config: TestConfig,
    requests_per_process: int,
    results: list,
):
    """The target function for each process, running its own event loop."""
    target_url = f"{config.url}/v1/public/template/oracle/bulk-insert"

    async def main():
        async with httpx.AsyncClient(timeout=30.0) as client:
            await run_concurrent_tasks(
                client,
                target_url,
                requests_per_process,
                config.batch_size,
                results,
                config.concurrency,
            )

    anyio.run(main, backend="asyncio", backend_options={"use_uvloop": True})

# --- Reporting ---

def print_summary_report(results: list[dict], duration: float):
    """Calculates and prints the final performance summary."""
    total_requests = len(results)
    if not total_requests:
        print("No requests were made.")
        return

    successful_requests = sum(1 for r in results if r["success"])
    failed_requests = total_requests - successful_requests
    avg_latency = sum(r["latency"] for r in results) / total_requests
    rps = successful_requests / duration if duration > 0 else 0

    print("\n--- Test Results ---")
    print(f"Total time: {duration:.2f}s")
    print(f"Total requests sent: {total_requests}")
    print(f"Successful requests: {successful_requests}")
    print(f"Failed requests: {failed_requests}")
    print(f"Requests per second (RPS): {rps:.2f}")
    print(f"Average latency: {avg_latency * 1000:.2f}ms")

    if failed_requests > 0:
        print("\n--- Sample Errors ---")
        error_samples = [r for r in results if not r["success"]][:5]
        for sample in error_samples:
            print(f"  - Status: {sample.get('status_code')}, Error: {sample.get('error')}")
    print("-" * 20)

# --- Main Orchestrator ---

def run_performance_test(config: TestConfig):
    """Orchestrates the performance test across multiple processes."""
    if config.requests % config.processes != 0:
        raise ValueError("Total requests must be divisible by the number of processes.")
    requests_per_process = config.requests // config.processes

    with Manager() as manager:
        results = manager.list()
        processes = []

        print(f"Starting test with {config.processes} processes...")
        print(f"Total requests: {config.requests}, Batch size: {config.batch_size}")
        print(f"Concurrency per process: {config.concurrency}")
        print("-" * 30)

        start_time = time.monotonic()

        for _ in range(config.processes):
            p = Process(
                target=worker_process,
                args=(config, requests_per_process, results),
            )
            processes.append(p)
            p.start()

        for p in processes:
            p.join()

        duration = time.monotonic() - start_time
        print_summary_report(list(results), duration)

def main():
    """Parses command-line arguments and runs the test."""
    parser = argparse.ArgumentParser(description="Multi-process API performance tester.")
    parser.add_argument("--url", type=str, default="http://0.0.0.0:8001", help="Base URL of the API.")
    parser.add_argument("-p", "--processes", type=int, default=4, help="Number of worker processes.")
    parser.add_argument("-c", "--concurrency", type=int, default=10, help="Number of concurrent tasks per process.")
    parser.add_argument("-n", "--requests", type=int, default=3000, help="Total number of requests to send.")
    parser.add_argument("-b", "--batch-size", type=int, default=50, help="Number of records per request.")
    args = parser.parse_args()

    config = TestConfig(**vars(args))
    run_performance_test(config)

if __name__ == "__main__":
    uvloop.install()
    main()