"""orchestrator 生图失败后的退避：403 额度不足不能当成 Vertex 429 空等。"""
from core.orchestrator import _generation_error_retry_delay


def test_quota_403_does_not_use_rate_limit_backoff():
    err = RuntimeError(
        'AIGenerationError: AI 生成失败：ClientError: API 返回错误 (HTTP 403): '
        '{"error":{"message":"用户额度不足, 剩余额度: ＄-0.48",'
        '"code":"insufficient_user_quota"}}'
    )
    assert _generation_error_retry_delay(err, attempt=0) is None


def test_safety_settings_400_does_not_retry():
    err = RuntimeError(
        "400 INVALID_ARGUMENT. Invalid value at 'safety_settings[4].category' "
        '"HARM_CATEGORY_IMAGE_HATE"'
    )
    assert _generation_error_retry_delay(err, attempt=0) is None


def test_true_429_still_backs_off():
    delay = _generation_error_retry_delay(RuntimeError("429 RESOURCE_EXHAUSTED"), attempt=0)
    assert delay == 12
    delay2 = _generation_error_retry_delay(RuntimeError("429 RESOURCE_EXHAUSTED"), attempt=1)
    assert delay2 == 24


def test_other_errors_use_short_backoff():
    delay = _generation_error_retry_delay(RuntimeError("连接超时"), attempt=0)
    assert delay == 1.5
