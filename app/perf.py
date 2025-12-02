import asyncio
import time
import httpx
import argparse
from polyfactory.factories.pydantic_factory import ModelFactory


from pydantic import BaseModel, Field

class SampleJSON(BaseModel):
    json_1: str = Field(..., max_length=255)
    json_2: dict[str, str]


class OracleRecord(BaseModel):
    col_1: str = Field(max_length=255, default="NA")
    col_2: SampleJSON = Field(..., description="JSON object with string keys and values")


class OracleRecordFactory(ModelFactory[OracleRecord]):
    __model__ = OracleRecord


async def run_worker(
    client: httpx.AsyncClient,
    target_url: str,
    requests_per_worker: int,
    batch_size: int,
    results: list,
):
    """A worker that sends a specified number of requests."""
    for _ in range(requests_per_worker):
        # Generate a batch of test data using the factory's build method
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


async def run_performance_test(
    base_url: str,
    concurrency: int,
    total_requests: int,
    batch_size: int
):
    """Orchestrates the performance test."""
    target_url = f"{base_url}/v1/public/template/oracle/bulk-insert"
    requests_per_worker = total_requests // concurrency
    results = []

    print(f"Starting test with {concurrency} concurrent workers...")
    print(f"Total requests: {total_requests}, Batch size: {batch_size}")
    print("-" * 30)

    start_time = time.monotonic()

    async with httpx.AsyncClient(timeout=30.0) as client:
        tasks = [
            run_worker(client, target_url, requests_per_worker, batch_size, results)
            for _ in range(concurrency)
        ]
        await asyncio.gather(*tasks)

    total_duration = time.monotonic() - start_time

    # --- Reporting ---
    successful_requests = sum(1 for r in results if r["success"])
    failed_requests = len(results) - successful_requests
    avg_latency = sum(r["latency"] for r in results) / len(results) if results else 0
    requests_per_second = successful_requests / total_duration if total_duration > 0 else 0

    print("\n--- Test Results ---")
    print(f"Total time: {total_duration:.2f}s")
    print(f"Total requests: {len(results)}")
    print(f"Successful requests: {successful_requests}")
    print(f"Failed requests: {failed_requests}")
    print(f"Requests per second (RPS): {requests_per_second:.2f}")
    print(f"Average latency: {avg_latency * 1000:.2f}ms")
    if failed_requests > 0:
        print("\n--- Sample Errors ---")
        error_samples = [r for r in results if not r["success"]][:5]
        for sample in error_samples:
            print(f"  - Status: {sample.get('status_code')}, Error: {sample.get('error')}")
    print("-" * 20)


def main():
    """Parses command-line arguments and runs the test."""
    parser = argparse.ArgumentParser(description="Simple API performance tester.")
    parser.add_argument("--url", type=str, default="http://0.0.0.0:8001", help="Base URL of the API.")
    parser.add_argument("-c", "--concurrency", type=int, default=10, help="Number of concurrent workers.")
    parser.add_argument("-n", "--requests", type=int, default=100, help="Total number of requests to send.")
    parser.add_argument("-b", "--batch-size", type=int, default=50, help="Number of records per bulk insert request.")
    args = parser.parse_args()

    if args.requests % args.concurrency != 0:
        raise ValueError("Total requests must be divisible by the concurrency level.")

    asyncio.run(run_performance_test(args.url, args.concurrency, args.requests, args.batch_size))


if __name__ == "__main__":
    main()


# TODO: replace asyncio with anyio for better compatibility with different event loops and uvloop
# TODO: add nice ui with https://github.com/Textualize/textual and replace print with textual console