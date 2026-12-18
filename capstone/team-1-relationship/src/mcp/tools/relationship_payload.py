"""Request bodies for POST /relationships?relationshipType=commercial|individual and PUT /relationships/{id}.

A trimmed copy of los_agents_common/relationship/payload_shapes.py (build_commercial_create_body,
build_individual_create_body, build_put_payload), which the capstone MCP package cannot import.
Create: commercial and individual. Update (PUT): commercial only.

Why the PUT body is rebuilt field by field instead of echoing the GET back: PUT replaces the whole
record, and the GET returns several fields in a different shape than the PUT accepts (state/country
ids, businessType, naics, config dropdowns). Echoing them unchanged silently nulls them.
"""

from typing import Optional

COMMERCIAL_CONFIG_FIELDS = ("fatcaCrsStatus", "amlStatus", "preferredContactMethod")

_FOREIGN_ADDRESS_FIELDS = (
    *(f"foreignPhysicalAddress{i}" for i in range(1, 7)),
    "foreignPhysicalCity", "foreignPhysicalState", "foreignPhysicalZip", "foreignPhysicalCountry",
    *(f"foreignMailAddress{i}" for i in range(1, 7)),
    "foreignMailCity", "foreignMailState", "foreignMailZip", "foreignMailCountry",
)

_MAILING_FROM_PHYSICAL = {
    "mAddress": "address", "mAddressLine2": "addressLine2", "mCity": "city", "mState": "state",
    "mZipCode": "zipCode", "mCountry": "country", "mCounty": "county",
}


def is_masked(value) -> bool:
    """True for a backend-redacted value (all asterisks)."""
    return isinstance(value, str) and len(value) > 0 and all(c == "*" for c in value)


def _str_or_empty(value) -> str:
    return "" if value is None or is_masked(value) else value


def _wrap_location_id(value, id_key: str):
    if value is None or value == "":
        return None
    if isinstance(value, dict):
        return value
    return {id_key: str(value)}


def _config_ref(value) -> Optional[dict]:
    if isinstance(value, dict):
        value = value.get("configId", value.get("config_id"))
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value)
    return {"configId": value} if isinstance(value, int) and not isinstance(value, bool) else None


def _preserve_config_ref(value, id_key: str, source_keys: tuple):
    if isinstance(value, dict):
        for key in source_keys:
            if value.get(key):
                return {id_key: value[key]}
        return None
    if value in (None, ""):
        return None
    return {id_key: value}


def build_commercial_create_body(business_name: str, profile_config_id: int) -> dict:
    """The body the Relationship page sends for a new COMMERCIAL relationship (doc.tx).

    Only businessName and the profile are filled in. Like production, a new relationship is always
    Active (status: True) and has no core unique ID - those can be changed later with update_relationship.
    """
    return {
        **{key: "" for key in _FOREIGN_ADDRESS_FIELDS},
        "isPhysicalForeignAddress": False,
        "isMailForeignAddress": False,
        "entityId": None,
        "businessName": business_name,
        "businessOpenDate": None, "dateOrganized": None, "businessType": None, "entityStatus": None,
        "entityProfiles": [{"profileId": {"configId": profile_config_id}}],
        "address": None, "addressLine2": None, "city": None, "state": None, "zipCode": None,
        "country": None, "map": None,
        "isMailingSameAsPhysical": False,
        "mAddress": None, "mAddressLine2": None, "mCity": None, "mState": None, "mZipCode": None,
        "mCountry": None,
        "naics": None, "additionalIndustries": [], "county": None, "censusTract": None, "mCounty": None,
        "dba": None,
        "coreUniqueId": None,
        "codatUniqueId": None, "countryOfOrigin": None, "fatcaCrsStatus": None, "amlStatus": None,
        "preferredContactMethod": None, "relationshipManagerEmail": None,
        "secondaryRelationshipManagerEmails": [],
        "status": True,
        "annualRevenue": None,
        "lastBeneficialOwnerCertificationDate": None, "lastBeneficialOwnerRecertificationDate": None,
        "businessContactName": None, "email": None, "notes": None, "additionalInfoDetails": None,
        "isHousehold": None, "isGoodStanding": None, "customerSince": None,
        "qualifiedToDoBusinessInState": None, "customFields": [], "website": None, "entityLinks": [],
        "branch": None, "businessEmail": None, "secondaryBusinessEmail": None,
        "tertiaryBusinessEmail": None, "businessContactNumber": None, "businessExtensionNumber": None,
        "businessFaxNumber": None, "commercialEntityPhones": [], "alternateAddresses": [],
        "dnc": False, "commercialEmailOptOut": False, "accountEligibility": None,
    }



def build_individual_create_body(first_name: str, last_name: str, profile_config_id: int) -> dict:
    """The body for a new INDIVIDUAL relationship (production: build_individual_create_body).

    An individual has firstName / lastName instead of businessName, and its own fields (prefix, gender,
    SSN, date of birth...) - all left empty here. Always Active, no core unique ID, same as commercial.
    """
    return {
        **{key: "" for key in _FOREIGN_ADDRESS_FIELDS},
        "isPhysicalForeignAddress": False,
        "isMailForeignAddress": False,
        "entityId": None,
        "individualPrefix": None,
        "firstName": first_name,
        "middleName": None,
        "lastName": last_name,
        "suffix": None, "alias": None, "individualGender": None, "maritalStatus": None,
        "workAuthorizationStatus": None, "fatcaCrsStatus": None, "amlStatus": None,
        "preferredContactMethod": None, "dba": None,
        "coreUniqueId": None, "codatUniqueId": None,
        "dateOfBirth": None,
        "email": None,
        "entityStatus": None,
        "entityProfiles": [{"profileId": {"configId": profile_config_id}}],
        "relationshipManagerEmail": None, "secondaryRelationshipManagerEmails": [],
        "address": None, "addressLine2": None, "city": None, "state": None, "zipCode": None,
        "country": None, "map": None,
        "isMailingSameAsPhysical": False,
        "mAddress": None, "mAddressLine2": None, "mCity": None, "mState": None, "mZipCode": None,
        "mCountry": None,
        "status": True,
        "county": None, "mCounty": None,
        "citizenshipStatus": None, "identificationDetails": [], "identificationDocument": None,
        "countryOfCitizenship": None,
        "customFields": [], "individualEntityPhones": [],
        "notes": None, "additionalInfoDetails": None, "isHousehold": None, "isGoodStanding": None,
        "branch": None,
        "secondaryIndividualEmail": None, "tertiaryIndividualEmail": None,
        "alternateAddresses": [],
    }

def _put_profiles(profiles) -> list:
    result = []
    for p in profiles or []:
        if isinstance(p, dict):
            profile_id = p.get("profileId") or {}
            result.append({
                "entityProfileId": p.get("entityProfileId"),
                "profileId": {"configId": profile_id.get("configId") if isinstance(profile_id, dict) else profile_id},
            })
    return result


def _mailing_address(merged: dict) -> dict:
    same = bool(merged.get("isMailingSameAsPhysical", False))
    source = ({m: merged.get(p) for m, p in _MAILING_FROM_PHYSICAL.items()} if same
              else {m: merged.get(m) for m in _MAILING_FROM_PHYSICAL})
    return {
        "isMailingSameAsPhysical": same,
        "mAddress": source["mAddress"],
        "mAddressLine2": source["mAddressLine2"],
        "mCity": source["mCity"],
        "mState": _wrap_location_id(source["mState"], "stateId"),
        "mZipCode": source["mZipCode"],
        "mCountry": _wrap_location_id(source["mCountry"], "countryId"),
        "mCounty": source["mCounty"],
    }


def build_put_body(entity_id: str, current: dict, changes: dict) -> dict:  # NOSONAR
    """Merge `changes` onto the current GET response, in the shape PUT /relationships/{id} expects.

    The EIN is always sent empty: the PUT stores it only when encrypted, which this server cannot do.
    The caller must refuse records that have an EIN stored, or this PUT erases it.
    """
    merged = {**current, **changes}

    business_type = _preserve_config_ref(merged.get("businessType"), "businessTypeId",
                                         ("businessTypeId", "configId"))
    business_type = ({"businessTypeId": ""} if business_type is None
                     else {"businessTypeId": str(business_type["businessTypeId"])})

    entity_status = merged.get("entityStatus")
    if isinstance(entity_status, dict):
        entity_status = {"configId": entity_status.get("configId")}

    zip_code = merged.get("zipCode")
    return {
        "primaryId": merged.get("primaryId"),
        "entityId": entity_id,
        "address": merged.get("address"),
        "addressLine2": merged.get("addressLine2"),
        "businessName": merged.get("businessName"),
        "businessOpenDate": merged.get("businessOpenDate"),
        "dateOrganized": merged.get("dateOrganized"),
        "businessType": business_type,
        "city": merged.get("city"),
        "country": _wrap_location_id(merged.get("country"), "countryId"),
        "dba": merged.get("dba"),
        "codatUniqueId": merged.get("codatUniqueId"),
        "email": merged.get("email"),
        "map": None,
        "naics": _preserve_config_ref(merged.get("naics"), "naicsCodeId", ("naicsCodeId", "configId")),
        "notes": merged.get("notes"),
        "relationshipManagerEmail": merged.get("relationshipManagerEmail"),
        "state": _wrap_location_id(merged.get("state"), "stateId"),
        "entityProfiles": _put_profiles(merged.get("entityProfiles")),
        "entityStatus": entity_status,
        "status": merged.get("status", True),
        "zipCode": None if is_masked(zip_code) else zip_code,
        "businessContactName": merged.get("businessContactName"),
        "encryptedValue": None,
        "ein": None,
        "coreUniqueId": merged.get("coreUniqueId"),
        "annualRevenue": merged.get("annualRevenue") or 0,
        "lastBeneficialOwnerCertificationDate": merged.get("lastBeneficialOwnerCertificationDate"),
        "lastBeneficialOwnerRecertificationDate": merged.get("lastBeneficialOwnerRecertificationDate"),
        **_mailing_address(merged),
        "isHousehold": merged.get("isHousehold"),
        "branch": merged.get("branch"),
        "isGoodStanding": merged.get("isGoodStanding"),
        "businessEmail": _str_or_empty(merged.get("businessEmail")),
        "secondaryBusinessEmail": merged.get("secondaryBusinessEmail"),
        "tertiaryBusinessEmail": merged.get("tertiaryBusinessEmail"),
        "businessContactNumber": _str_or_empty(merged.get("businessContactNumber")),
        "businessExtensionNumber": _str_or_empty(merged.get("businessExtensionNumber")),
        "businessFaxNumber": merged.get("businessFaxNumber"),
        "commercialEntityPhones": merged.get("commercialEntityPhones") or [],
        **{key: _str_or_empty(merged.get(key)) for key in _FOREIGN_ADDRESS_FIELDS},
        "isPhysicalForeignAddress": merged.get("isPhysicalForeignAddress"),
        "isMailForeignAddress": merged.get("isMailForeignAddress"),
        "additionalInfoDetails": _str_or_empty(merged.get("additionalInfoDetails")),
        "county": merged.get("county"),
        "censusTract": merged.get("censusTract"),
        "alternateAddresses": merged.get("alternateAddresses") or [],
        **{field: _config_ref(merged.get(field)) for field in COMMERCIAL_CONFIG_FIELDS},
        "countryOfOrigin": merged.get("countryOfOrigin"),
        "additionalIndustries": merged.get("additionalIndustries") or [],
        "secondaryRelationshipManagerEmails": merged.get("secondaryRelationshipManagerEmails") or [],
        "customFields": [
            {"customFieldId": str(cf.get("customFieldId", "")), "customFieldValue": cf.get("customFieldValue")}
            for cf in merged.get("customFields") or [] if isinstance(cf, dict)
        ],
        "website": merged.get("website"),
        "entityLinks": merged.get("entityLinks") or [],
    }
 