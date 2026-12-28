from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
import asyncio
import logging

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

from app.api import (
    admin_catalogue,
    admin_files,
    admin_materials,
    admin_paper_inventory,
    admin_question_drafts,
    admin_questions,
    admin_review,
    admin_rubrics,
    admin_sources,
    admin_users,
    analytics,
    assistant,
    attempts,
    auth,
    bookmarks,
    coverage,
    health,
    learning,
    lectures,
    me,
    mock_papers,
    news,
    results,
    student_reviews,
    study,
    trends,
    writing_practice,
)
from app.api.upload_limit import install_upload_limit
from app.errors import install_error_handlers
from app.services.startup import prepare_database


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await run_in_threadpool(prepare_database)
    if os.getenv("COMPASS_PRELOAD") == "1":
        preload = asyncio.create_task(run_in_threadpool(warm_assistant))
        yield
        await preload
    else:
        yield


def warm_assistant():
    from app.ai.encoder import get_encoder
    from app.ai.text_windows import get_nlp
    try:
        get_nlp()
        get_encoder()
    except Exception:
        logging.getLogger(__name__).warning("Assistant could not warm up. Check the local model cache.")


app = FastAPI(title="CSS Compass AI", version="0.1.0", lifespan=lifespan)
install_upload_limit(app)
install_error_handlers(app)
for module in (
    health,
    auth,
    me,
    learning,
    lectures,
    news,
    study,
    trends,
    bookmarks,
    coverage,
    attempts,
    mock_papers,
    writing_practice,
    results,
    student_reviews,
    analytics,
    assistant,
    admin_catalogue,
    admin_files,
    admin_materials,
    admin_paper_inventory,
    admin_question_drafts,
    admin_questions,
    admin_rubrics,
    admin_sources,
    admin_review,
    admin_users,
):
    app.include_router(module.router, prefix="/api/v1")
