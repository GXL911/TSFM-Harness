# Two-zone ENTSO-E collection attempt

**Status: data research deferred by the user after a platform outage, 2026-10-22.**

The fixed DE_LU/FR October 2025 protocol and admission/study implementation are available in [the guide](../../docs/entsoe_two_zone.md). The supplied original ZIP's four collector files exactly match the existing standalone extraction; all 26 offline collector tests passed again.

The authenticated production API returned **eight HTTP 599 responses**, covering both planned zones, with `uu-gateway-router/connectTimeout`. The [collection status](collection_status.json) records zero admitted zones and zero model calls. [collection_attempt.tar.gz](collection_attempt.tar.gz) preserves the protocol, public query parameters, timestamps and all eight response bodies; each response matches its one recorded checksum. No credential or credential file is included. The user independently observed the same 599 on the platform website and explicitly asked to skip data collection for now. Token validity remains unconfirmed.

This is a retained collection failure, not a completed data study. No raw price table, 140-cell execution, forecast accuracy, real zone coverage or publication-vintage claim is made. Continue with the same directory and protocol when the user resumes this work; the downloader reuses successful zones and retries transient failures at most three times per invocation. No outcome-based zone/date substitution is permitted.
