import asyncio
import json
import os
import httpx
from dotenv import load_dotenv

load_dotenv()

SAMPLE_TEXT = "An employee submits a leave request. The manager reviews the request. If approved, HR processes the leave. If rejected, the employee is notified and the process ends."

async def main():
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    print("=" * 60)
    print("TESTING BPMN EXTRACTION BACKEND")
    print("=" * 60)
    print(f"DEEPSEEK_API_KEY Configured: {bool(api_key)}")
    print(f"Sample Input:\n\"{SAMPLE_TEXT}\"\n")

    # Direct function test if key is present
    if api_key and api_key != "your_deepseek_api_key_here":
        from pipeline import run_extraction
        try:
            print("Invoking hybrid extraction pipeline...")
            outcome = await run_extraction(SAMPLE_TEXT)
            result = outcome.model
            print(f"Source: {outcome.source}")
            print("\nSUCCESS! Extracted BPMN Model Response:")
            print(json.dumps(result.model_dump(by_alias=True), indent=2))
        except Exception as e:
            print(f"Extraction failed with error: {e}")
    else:
        print("Note: DEEPSEEK_API_KEY is not configured yet in backend/.env.")
        print("Please add your key in backend/.env to run live extraction with DeepSeek.")

if __name__ == "__main__":
    asyncio.run(main())
