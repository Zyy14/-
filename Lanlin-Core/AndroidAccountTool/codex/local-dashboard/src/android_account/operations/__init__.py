"""Operations for Android account bitable data.

The operation layer keeps table lookup and record retrieval out of individual
scripts.  New business-specific scripts can build on :class:`AndroidAccountOperations`
without reimplementing Feishu authentication or pagination.  Business scripts
keep writes behind their own explicit confirmation flags.
"""

from .core import (
    DEFAULT_METADATA_PATH,
    AndroidAccountOperations,
    TableNotFoundError,
    filter_records,
    redact_record,
)
from .registration import RegistrationCandidate, RegistrationPlan, build_registration_plan
from .registration_status import (
    RegistrationStatusSyncPlan,
    RegistrationStatusUpdate,
    build_registration_status_sync_plan,
)
from .ip_duplicates import NewIp, find_ip_duplicates, load_new_ips
from .introductions import (
    IntroductionSelection,
    IntroductionTarget,
    OpeningAssessment,
    assess_similarity,
    assess_opening_similarity,
    extract_unique_name,
    select_introduction_targets,
)

__all__ = [
    "AndroidAccountOperations",
    "DEFAULT_METADATA_PATH",
    "TableNotFoundError",
    "filter_records",
    "redact_record",
    "RegistrationCandidate",
    "RegistrationPlan",
    "build_registration_plan",
    "RegistrationStatusSyncPlan",
    "RegistrationStatusUpdate",
    "build_registration_status_sync_plan",
    "NewIp",
    "find_ip_duplicates",
    "load_new_ips",
    "IntroductionSelection",
    "IntroductionTarget",
    "OpeningAssessment",
    "assess_similarity",
    "assess_opening_similarity",
    "extract_unique_name",
    "select_introduction_targets",
]
