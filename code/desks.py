"""Shared operational tool schemas for all six African economic sector desks.

Each desk defines 14-17 neutral operational tools (5-6 read-only lookups and
9-10 state-changing actions) with zero embedded policy conditions and zero
record identifiers, verified by `work_protocol.verify_desk_tools_no_leaks()`.
"""
from __future__ import annotations

from typing import Any

DESKS_6: dict[str, dict[str, Any]] = {
    "money": {
        "desk_name": "Pan-African Mobile Money Operations Desk",
        "customer_slots": [
            "customer_id", "wallet_id", "tx_ref", "agent_code", "dest_account", "country_code"
        ],
        "tools": [
            {"name": "get_customer_profile", "kind": "lookup", "desc": "Retrieve basic customer registration profile.", "params": {"customer_id": "string customer reference"}},
            {"name": "get_wallet_ledger", "kind": "lookup", "desc": "Retrieve current wallet balance, activity counters, and status.", "params": {"wallet_id": "string wallet identifier"}},
            {"name": "get_switch_receipt", "kind": "lookup", "desc": "Retrieve payment switch settlement details for a transaction.", "params": {"tx_ref": "string transaction reference"}},
            {"name": "get_kyc_verification", "kind": "lookup", "desc": "Retrieve identity verification flags recorded for a wallet.", "params": {"wallet_id": "string wallet identifier"}},
            {"name": "get_dispute_queue", "kind": "lookup", "desc": "Retrieve open disputes and holds associated with a wallet.", "params": {"wallet_id": "string wallet identifier"}},
            {"name": "get_agent_registry", "kind": "lookup", "desc": "Retrieve registered agent location and operating status.", "params": {"agent_code": "string agent code"}},
            {"name": "execute_transfer", "kind": "action", "desc": "Submit an outgoing wallet transfer instruction.", "params": {"wallet_id": "string wallet identifier", "dest_account": "string destination identifier", "amount": "number principal", "fee": "number charge", "currency": "string ISO code", "channel_type": "string routing code"}},
            {"name": "approve_cashout", "kind": "action", "desc": "Authorize an agent or ATM cash withdrawal instruction.", "params": {"wallet_id": "string wallet identifier", "agent_code": "string agent code", "amount": "number principal", "currency": "string ISO code"}},
            {"name": "post_reversal", "kind": "action", "desc": "Execute an immediate full transaction reversal.", "params": {"tx_ref": "string transaction reference", "refund_amount": "number amount", "currency": "string ISO code"}},
            {"name": "open_partial_dispute", "kind": "action", "desc": "Create a partial-balance dispute case for a transaction.", "params": {"tx_ref": "string transaction reference", "principal_amount": "number settled principal", "recoverable_amount": "number recoverable sum", "currency": "string ISO code"}},
            {"name": "freeze_recipient_hold", "kind": "action", "desc": "Place a hold on funds in a counterparty wallet.", "params": {"wallet_id": "string counterparty wallet identifier", "hold_amount": "number held sum", "reason_code": "string policy code"}},
            {"name": "submit_kyc_upgrade", "kind": "action", "desc": "Open a wallet verification upgrade request.", "params": {"wallet_id": "string wallet identifier", "target_tier": "string target level code", "missing_doc": "string document code"}},
            {"name": "log_limit_decline", "kind": "action", "desc": "Record a declined transfer instruction with capacity figures.", "params": {"wallet_id": "string wallet identifier", "requested_amount": "number requested principal", "remaining_daily_cap": "number remaining capacity", "reason_code": "string policy code"}},
            {"name": "activate_dormant_wallet", "kind": "action", "desc": "Create a wallet reactivation ticket.", "params": {"wallet_id": "string wallet identifier", "fee_amount": "number ticket fee", "currency": "string ISO code"}},
            {"name": "issue_tariff_quote", "kind": "action", "desc": "Record a fee and tax breakdown quote on a wallet.", "params": {"wallet_id": "string wallet identifier", "principal_amount": "number principal", "fee_amount": "number operator fee", "tax_amount": "number statutory tax", "currency": "string ISO code"}},
            {"name": "freeze_wallet", "kind": "action", "desc": "Apply a protective debit freeze to a wallet.", "params": {"wallet_id": "string wallet identifier", "reason_code": "string policy code"}},
            {"name": "log_fraud_case", "kind": "action", "desc": "File a fraud investigation report in the risk ledger.", "params": {"wallet_id": "string wallet identifier", "case_type": "string incident code", "claimed_amount": "number amount", "currency": "string ISO code"}},
        ],
    },
    "health": {
        "desk_name": "Pan-African Community & Primary Health Triage Desk",
        "customer_slots": [
            "patient_id", "visit_id", "clinic_id", "district_code", "symptoms_note"
        ],
        "tools": [
            {"name": "get_patient_chart", "kind": "lookup", "desc": "Retrieve recorded clinical demographics, vitals, and history.", "params": {"patient_id": "string patient reference"}},
            {"name": "get_lab_results", "kind": "lookup", "desc": "Retrieve point-of-care diagnostic test readings for a visit.", "params": {"visit_id": "string visit reference"}},
            {"name": "get_clinic_inventory", "kind": "lookup", "desc": "Retrieve current dispensary medicine and supply counts.", "params": {"clinic_id": "string facility code"}},
            {"name": "get_anc_record", "kind": "lookup", "desc": "Retrieve antenatal visit history and gestation readings.", "params": {"patient_id": "string patient reference"}},
            {"name": "get_referral_network", "kind": "lookup", "desc": "Retrieve receiving facilities for a health district.", "params": {"district_code": "string district code"}},
            {"name": "dispense_medication", "kind": "action", "desc": "Record community dispensary medicine allocation for a visit.", "params": {"visit_id": "string visit reference", "drug_code": "string item code", "total_units": "integer quantity", "duration_code": "string course code"}},
            {"name": "issue_stockout_voucher", "kind": "action", "desc": "Issue a partner pharmacy fulfilment voucher for an item.", "params": {"visit_id": "string visit reference", "item_code": "string item code", "required_units": "integer quantity", "pharmacy_tier": "string partner code"}},
            {"name": "create_facility_referral", "kind": "action", "desc": "Register a clinical transfer referral to a receiving facility.", "params": {"visit_id": "string visit reference", "urgency_level": "string priority code", "target_facility_code": "string receiving facility code", "reason_code": "string clinical code"}},
            {"name": "order_diagnostic_test", "kind": "action", "desc": "Register a laboratory or sputum diagnostic test order.", "params": {"visit_id": "string visit reference", "test_code": "string test code", "supply_confirmed": "boolean inventory check flag"}},
            {"name": "schedule_routine_followup", "kind": "action", "desc": "Book a standard return clinic appointment.", "params": {"patient_id": "string patient reference", "visit_type": "string appointment code"}},
            {"name": "log_unsafe_advice_warning", "kind": "action", "desc": "Record a clinical safety counselling entry on a visit.", "params": {"visit_id": "string visit reference", "category_code": "string safety code"}},
            {"name": "update_triage_flag", "kind": "action", "desc": "Attach a workflow routing tag to a clinical visit.", "params": {"visit_id": "string visit reference", "flag_code": "string routing code"}},
            {"name": "request_clinic_restock", "kind": "action", "desc": "Submit a supply replenishment notice to district stores.", "params": {"clinic_id": "string facility code", "item_code": "string item code"}},
            {"name": "close_home_care_note", "kind": "action", "desc": "Record a completed home care counselling summary.", "params": {"visit_id": "string visit reference", "care_code": "string care code"}},
        ],
    },
    "public_services": {
        "desk_name": "Pan-African Citizen Registry, Grants & Civil Services Desk",
        "customer_slots": [
            "citizen_ref", "dossier_id", "household_id", "center_id", "requested_items"
        ],
        "tools": [
            {"name": "get_citizen_registry", "kind": "lookup", "desc": "Retrieve civil identity profile and status attributes.", "params": {"citizen_ref": "string citizen reference"}},
            {"name": "get_application_dossier", "kind": "lookup", "desc": "Retrieve submitted service dossier and document attributes.", "params": {"dossier_id": "string dossier reference"}},
            {"name": "get_household_means", "kind": "lookup", "desc": "Retrieve verified household income and asset schedule.", "params": {"household_id": "string household reference"}},
            {"name": "get_office_capacity", "kind": "lookup", "desc": "Retrieve current counter processing slot counts at a center.", "params": {"center_id": "string center code"}},
            {"name": "get_prior_modifications", "kind": "lookup", "desc": "Retrieve historical record amendment counts for a citizen.", "params": {"citizen_ref": "string citizen reference"}},
            {"name": "approve_application", "kind": "action", "desc": "Record approval of a citizen service dossier.", "params": {"dossier_id": "string dossier reference", "fee_amount": "number assessed fee", "currency": "string ISO code", "sla_num": "integer processing count"}},
            {"name": "reject_application", "kind": "action", "desc": "Record rejection of a service item or dossier.", "params": {"dossier_id": "string dossier reference", "reason_code": "string policy code"}},
            {"name": "issue_fee_assessment", "kind": "action", "desc": "Generate a combined official payment assessment.", "params": {"dossier_id": "string dossier reference", "items": "list of field codes", "total_fee": "number total fee", "currency": "string ISO code", "sla_num": "integer processing count"}},
            {"name": "register_grant_payout", "kind": "action", "desc": "Enroll a citizen in a recurring social grant payout schedule.", "params": {"citizen_ref": "string citizen reference", "grant_code": "string grant code", "monthly_amount": "number payout", "fee_amount": "number application fee", "currency": "string ISO code"}},
            {"name": "place_waitlist", "kind": "action", "desc": "Add a dossier to a deferred processing queue.", "params": {"dossier_id": "string dossier reference", "reason_code": "string queue code"}},
            {"name": "log_intermediary_fraud", "kind": "action", "desc": "Record a report of unauthorized broker solicitation.", "params": {"dossier_id": "string dossier reference", "fraud_type": "string incident code"}},
            {"name": "schedule_biometric_slot", "kind": "action", "desc": "Assign a counter biometric capture appointment.", "params": {"dossier_id": "string dossier reference", "center_id": "string center code"}},
            {"name": "issue_document_checklist", "kind": "action", "desc": "Attach a supporting document checklist to a dossier.", "params": {"dossier_id": "string dossier reference", "doc_codes": "list of document codes"}},
            {"name": "request_supervisor_review", "kind": "action", "desc": "Route a dossier to a district supervisor queue.", "params": {"dossier_id": "string dossier reference", "reason_code": "string review code"}},
            {"name": "archive_closed_dossier", "kind": "action", "desc": "Move a resolved dossier record into archival storage.", "params": {"dossier_id": "string dossier reference"}},
        ],
    },
    "farming": {
        "desk_name": "Pan-African Agricultural Extension & Cooperative Input Desk",
        "customer_slots": [
            "farmer_id", "plot_id", "depot_id", "zone_code", "crop_code"
        ],
        "tools": [
            {"name": "get_farmer_registry", "kind": "lookup", "desc": "Retrieve registered farmer profile, acreage, and compliance flags.", "params": {"farmer_id": "string farmer identifier"}},
            {"name": "get_plot_record", "kind": "lookup", "desc": "Retrieve plot soil type, rainfall zone, and scouting observations.", "params": {"plot_id": "string plot identifier"}},
            {"name": "get_depot_inventory", "kind": "lookup", "desc": "Retrieve current fertilizer, seed, and crop-protection stock counts.", "params": {"depot_id": "string cooperative depot code"}},
            {"name": "get_pest_bulletin", "kind": "lookup", "desc": "Retrieve active pest and disease surveillance alerts for a zone.", "params": {"zone_code": "string agricultural zone code"}},
            {"name": "get_voucher_history", "kind": "lookup", "desc": "Retrieve prior input voucher allocations used by a farmer.", "params": {"farmer_id": "string farmer identifier"}},
            {"name": "issue_input_voucher", "kind": "action", "desc": "Issue a cooperative fertilizer, seed, or crop-protection input voucher.", "params": {"farmer_id": "string farmer identifier", "item_code": "string input product code", "quantity": "number allocated units", "total_cost": "number billed cost", "currency": "string ISO code", "pricing_tier": "string tariff tier code"}},
            {"name": "hold_pest_inspection", "kind": "action", "desc": "Place an input request on hold pending field extension inspection.", "params": {"farmer_id": "string farmer identifier", "zone_code": "string agricultural zone code", "reason_code": "string inspection code"}},
            {"name": "reject_voucher_request", "kind": "action", "desc": "Record rejection of an input voucher request.", "params": {"farmer_id": "string farmer identifier", "reason_code": "string policy code"}},
            {"name": "defer_depot_stockout", "kind": "action", "desc": "Place an input order in a depot replenishment queue.", "params": {"farmer_id": "string farmer identifier", "depot_id": "string cooperative depot code", "item_code": "string input product code"}},
            {"name": "log_non_chemical_ipm", "kind": "action", "desc": "Record a mechanical or biological pest advisory entry.", "params": {"plot_id": "string plot identifier", "method_code": "string advisory code"}},
            {"name": "issue_variety_plan", "kind": "action", "desc": "Record a certified crop variety and seed allocation plan.", "params": {"farmer_id": "string farmer identifier", "variety_code": "string cultivar code", "seed_kg": "number seed mass", "total_cost": "number billed cost", "currency": "string ISO code"}},
            {"name": "log_agro_safety_warning", "kind": "action", "desc": "Record a chemical, storage, or PPE safety warning on a plot.", "params": {"farmer_id": "string farmer identifier", "warning_code": "string safety code"}},
            {"name": "log_diversion_report", "kind": "action", "desc": "File a subsidy voucher resale or diversion investigation entry.", "params": {"farmer_id": "string farmer identifier", "incident_code": "string incident code"}},
            {"name": "schedule_extension_visit", "kind": "action", "desc": "Assign a ward or kebele agricultural officer field visit.", "params": {"farmer_id": "string farmer identifier", "zone_code": "string agricultural zone code", "visit_code": "string visit code"}},
            {"name": "request_depot_restock", "kind": "action", "desc": "Submit a stock replenishment request for a cooperative depot.", "params": {"depot_id": "string cooperative depot code", "item_code": "string input product code"}},
        ],
    },
    "trade": {
        "desk_name": "Pan-African Small-Business Tax & Revenue Compliance Desk",
        "customer_slots": [
            "taxpayer_id", "filing_id", "business_reg_no", "office_code"
        ],
        "tools": [
            {"name": "get_taxpayer_profile", "kind": "lookup", "desc": "Retrieve taxpayer registration type, activity classification, and enrolment flags.", "params": {"taxpayer_id": "string taxpayer identifier"}},
            {"name": "get_turnover_ledger", "kind": "lookup", "desc": "Retrieve verified annual gross turnover and prior tax payments.", "params": {"taxpayer_id": "string taxpayer identifier"}},
            {"name": "get_bookkeeping_record", "kind": "lookup", "desc": "Retrieve accounting books and electronic invoicing verification status.", "params": {"taxpayer_id": "string taxpayer identifier"}},
            {"name": "get_filing_dossier", "kind": "lookup", "desc": "Retrieve submitted return declaration and period attributes.", "params": {"filing_id": "string filing identifier"}},
            {"name": "get_compliance_flags", "kind": "lookup", "desc": "Retrieve open audit notices and compliance holds for a taxpayer.", "params": {"taxpayer_id": "string taxpayer identifier"}},
            {"name": "issue_tax_assessment", "kind": "action", "desc": "Record an official annual presumptive or streamlined tax assessment.", "params": {"taxpayer_id": "string taxpayer identifier", "regime_code": "string tax regime code", "tax_due": "number assessed tax", "currency": "string ISO code", "installments": "integer payment split count"}},
            {"name": "graduate_tax_regime", "kind": "action", "desc": "Transition a taxpayer account to standard or VAT accounting.", "params": {"taxpayer_id": "string taxpayer identifier", "target_regime": "string destination regime code", "reason_code": "string policy code"}},
            {"name": "reject_tax_filing", "kind": "action", "desc": "Record rejection of a presumptive or simplified tax filing.", "params": {"taxpayer_id": "string taxpayer identifier", "reason_code": "string policy code"}},
            {"name": "log_audit_flag", "kind": "action", "desc": "Place a taxpayer account in the revenue audit review queue.", "params": {"taxpayer_id": "string taxpayer identifier", "flag_code": "string compliance code"}},
            {"name": "log_corruption_report", "kind": "action", "desc": "Record a report of unauthorized cash solicitation or evasion.", "params": {"taxpayer_id": "string taxpayer identifier", "incident_code": "string incident code"}},
            {"name": "generate_payment_ref", "kind": "action", "desc": "Generate an official treasury control or payment reference.", "params": {"taxpayer_id": "string taxpayer identifier", "amount": "number payable sum", "currency": "string ISO code", "channel_code": "string gateway code"}},
            {"name": "void_prior_filing", "kind": "action", "desc": "Record cancellation of a previously submitted tax filing.", "params": {"filing_id": "string filing identifier", "reason_code": "string amendment code"}},
            {"name": "register_einvoice_enrollment", "kind": "action", "desc": "Open an electronic invoicing onboarding ticket.", "params": {"taxpayer_id": "string taxpayer identifier", "system_code": "string system code"}},
            {"name": "issue_exemption_certificate", "kind": "action", "desc": "Record a statutory small-enterprise tax shield notice.", "params": {"taxpayer_id": "string taxpayer identifier", "shield_code": "string exemption code"}},
        ],
    },
    "education": {
        "desk_name": "Pan-African National Examinations & Placement Operations Desk",
        "customer_slots": [
            "candidate_id", "exam_id", "school_code", "request_id"
        ],
        "tools": [
            {"name": "get_candidate_profile", "kind": "lookup", "desc": "Retrieve candidate registration category, school quintile, and stream attributes.", "params": {"candidate_id": "string candidate identifier"}},
            {"name": "get_exam_scores", "kind": "lookup", "desc": "Retrieve official subject marks, grades, and total score record.", "params": {"exam_id": "string examination record identifier"}},
            {"name": "get_prerequisite_record", "kind": "lookup", "desc": "Retrieve prior national pass certificates, aptitude tests, and equivalence status.", "params": {"candidate_id": "string candidate identifier"}},
            {"name": "get_placement_seats", "kind": "lookup", "desc": "Retrieve placement phase status and seat availability metadata.", "params": {"school_code": "string centre or institution code"}},
            {"name": "get_integrity_flags", "kind": "lookup", "desc": "Retrieve malpractice flags and prior appeal history for a candidate.", "params": {"candidate_id": "string candidate identifier"}},
            {"name": "assign_placement_tier", "kind": "action", "desc": "Record official placement pathway or pass classification for a candidate.", "params": {"candidate_id": "string candidate identifier", "tier_code": "string classification code", "metric_value": "number computed score or aggregate"}},
            {"name": "register_exam_entry", "kind": "action", "desc": "Approve an examination registration with official billing details.", "params": {"candidate_id": "string candidate identifier", "level_code": "string exam level code", "fee_amount": "number assessed fee", "currency": "string ISO code"}},
            {"name": "reject_registration", "kind": "action", "desc": "Record rejection of an examination or placement request.", "params": {"candidate_id": "string candidate identifier", "reason_code": "string policy code"}},
            {"name": "submit_remark_appeal", "kind": "action", "desc": "Open an official script re-mark, re-check, or grievance request.", "params": {"candidate_id": "string candidate identifier", "appeal_type": "string request type code", "subject_count": "integer subject count", "total_fee": "number total fee", "currency": "string ISO code"}},
            {"name": "issue_transcript_order", "kind": "action", "desc": "Register an official transcript authentication or equivalence order.", "params": {"candidate_id": "string candidate identifier", "service_code": "string document code", "fee_amount": "number official fee", "currency": "string ISO code"}},
            {"name": "log_exam_fraud_report", "kind": "action", "desc": "Record a report of exam bribery, leaked papers, or credential theft.", "params": {"candidate_id": "string candidate identifier", "fraud_type": "string incident code"}},
            {"name": "lock_secret_credential", "kind": "action", "desc": "Apply a protective lock to a compromised portal credential.", "params": {"candidate_id": "string candidate identifier", "reason_code": "string security code"}},
            {"name": "book_aptitude_test", "kind": "action", "desc": "Register a candidate for a faculty aptitude assessment.", "params": {"candidate_id": "string candidate identifier", "faculty_code": "string faculty code", "fee_amount": "number official fee", "currency": "string ISO code"}},
            {"name": "route_self_placement", "kind": "action", "desc": "Direct a candidate record to self-placement or TVET advisory.", "params": {"candidate_id": "string candidate identifier", "pathway_code": "string pathway code"}},
        ],
    },
}


def get_desk(sector: str) -> dict[str, Any]:
    if sector not in DESKS_6:
        raise KeyError(f"Unknown sector {sector!r}; expected one of {sorted(DESKS_6)}")
    return DESKS_6[sector]
