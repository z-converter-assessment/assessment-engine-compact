"""`python -m assessment_engine_compact.consumer` 진입점."""

import asyncio

from assessment_engine_compact.consumer.main import main

if __name__ == "__main__":
    asyncio.run(main())
