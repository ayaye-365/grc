package mvp.organization

default decision := "REJECTED"

decision := "AUTHORIZED" if {
    input.use_case == "compliance.analysis"
    not input.organization_mismatch
    not input.organization_policy_denied
    not input.classification_missing
    not input.sensitive_data
}

decision := "MASKED" if {
    input.use_case == "compliance.analysis"
    not input.organization_mismatch
    not input.organization_policy_denied
    not input.classification_missing
    input.sensitive_data
    input.masking_allowed
}
