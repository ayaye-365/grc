package mvp.platform

default decision := "REJECTED"

decision := "AUTHORIZED" if {
    input.use_case == "compliance.analysis"
    input.destination_profile == "local-compliance-demo"
    not input.organization_mismatch
    not input.quota_exceeded
    not input.classification_missing
    not input.platform_policy_denied
}
