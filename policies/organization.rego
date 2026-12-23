package mvp.organization

default decision := "REJECTED"

decision := "AUTHORIZED" {
    input.use_case == "compliance.analysis"
    not input.organization_mismatch
}

decision := "MASKED" {
    input.sensitive_data
    input.masking_allowed
}
