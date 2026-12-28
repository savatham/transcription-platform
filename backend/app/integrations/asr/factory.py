from app.core.config import Settings
from app.integrations.asr.base import AsrEngine
from app.integrations.asr.fake import FakeAsrEngine


def create_asr_engine(settings: Settings) -> AsrEngine:
    match settings.asr_provider:
        case "fake":
            return FakeAsrEngine()
