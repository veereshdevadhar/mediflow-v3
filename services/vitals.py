"""Configured (illustrative, env-overridable) vital-sign alert rules shared by manual entry and device ingest."""
import os

def _f(name, default): return float(os.getenv(name, default))

def vital_flags(v: dict):
    flags = []
    spo2, hr, sbp, temp, rr = (v.get(k) for k in ("spo2", "heart_rate", "systolic_bp", "temperature", "respiratory_rate"))
    if spo2 is not None and spo2 < _f("MONITOR_LOW_SPO2_THRESHOLD", "90"): flags.append("low_spo2_configured_alert")
    if hr is not None and (hr < _f("MONITOR_LOW_HEART_RATE_THRESHOLD", "40") or hr > _f("MONITOR_HIGH_HEART_RATE_THRESHOLD", "130")): flags.append("heart_rate_configured_alert")
    if sbp is not None and (sbp < _f("MONITOR_LOW_SYSTOLIC_BP_THRESHOLD", "90") or sbp > _f("MONITOR_HIGH_SYSTOLIC_BP_THRESHOLD", "180")): flags.append("systolic_bp_configured_alert")
    if temp is not None and (temp < _f("MONITOR_LOW_TEMPERATURE_THRESHOLD", "35") or temp >= _f("MONITOR_HIGH_TEMPERATURE_THRESHOLD", "39")): flags.append("temperature_configured_alert")
    if rr is not None and (rr < _f("MONITOR_LOW_RESP_RATE_THRESHOLD", "8") or rr > _f("MONITOR_HIGH_RESP_RATE_THRESHOLD", "28")): flags.append("respiratory_rate_configured_alert")
    return flags
