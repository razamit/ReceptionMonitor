package com.rzailabs.receptionmonitor.upload.chunk

import com.rzailabs.receptionmonitor.model.BudgetProfile

/**
 * Ride header values that come neither from the filter nor from the ticks. Device
 * names must already be cleaned (HeaderText, DeviceIdentity); the schema checks it.
 */
data class HeaderContext(
    val appVersion: String,
    val osVersion: String,
    val deviceMaker: String,
    val deviceModel: String,
    val consentVersion: Int,
    val budgetProfile: BudgetProfile = BudgetProfile.LIGHT,
)
