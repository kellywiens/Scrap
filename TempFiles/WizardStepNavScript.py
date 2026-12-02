from Posse import Date

from Posse.PythonModules.BusinessLicensing import (
    CopyOwnerPhysicalAddressToMailingAddress,
    SyncApplicationLicenseTypes
)
from Posse.PythonModules.Questionnaire import RelateLicenseTypesFromQuestionnaire
from Posse.PythonModules.DocumentChecklist import (
    GetMissingChecklistDocTypes,
    UpdateDocumentChecklistItems
)
from Posse.PythonModules.Validation import (
    IsEmailValid,
    ValidateSingleVehicleAndEventTypes,
    ValidateVehicleInformation,
    ValidateTaxiChild,
    ValidateTaxiParentAndChild
)
from Posse.PythonModules.Core import GetMessage


# -----------------------------------------------------------------------------
# Methods
# -----------------------------------------------------------------------------
def ValidateEmailAddress(job, fieldName):
    emailAddress = job[fieldName]
    if emailAddress and not IsEmailValid(emailAddress.strip()):
        job.QueueBusinessErrorForColumn(
            GetMessage(this.dataArea, "BL00001"), fieldName
        )
        RaiseQueuedErrors()


def ValidateGettingStartedStep(job):
    if not job["ActivityStartDate"]:
        job.QueueBusinessErrorForColumn(
            GetMessage(this.dataArea, "BL00002"), "ActivityStartDate"
        )

    if job["ParentLicenseQuestion"] == "Yes":
        if not job.onlyRelated["ParentLicense"]:
            job.QueueBusinessErrorForEndPoint(
                GetMessage(this.dataArea, "BL00003"), "ParentLicense"
            )
    else:
        job.related["ParentLicense"] = None

    if job["NewOrExistingBusiness"] == "Existing Business":
        if not job.onlyRelated["Business"]:
            job.QueueBusinessErrorForEndPoint(GetMessage(this.dataArea, "BL00004"), "Business")
    else:
        job.related["Business"] = None
    SetLanguage(this)

def BusinessStepComplete(job):
    # Do validation for email first so the error can be queued
    ValidateEmailAddress(job, "B_BusinessContactEmail")

    # This step is hidden if the application is against an existing business
    if job["NewOrExistingBusiness"] == "Existing Business":
        return True

    # Check for data in mandatory fields
    details = [
        "B_LegalName",
        "B_BusinessPhoneNumber",
        "B_BusinessContactName",
        "B_ContactPhoneType",
        "B_ContactPhoneNumber",
        "B_BusinessContactEmail",
        "B_PreferredContactMethod",
    ]

    mailingAddressDetails = [
        "BL_MailingStreetAddress",
        "BL_MailingCountry",
        "BL_MailingStateProvince",
        "BL_MailingCityTown",
        "BL_MailingZipPostalCode",
    ]

    for detail in details:
        if not job[detail]:
            return False

    if job['BL_MailingAddressType'] == 'Civic':
        for detail in mailingAddressDetails:
            if not job[detail]:
                return False
    elif job['BL_MailingAddressType'] == "Other / International":
        if not job['B_BusinessMailingAddress']:
            return False
    else:
        return False

    if (job["LocationAddressedQuestion"] == "Yes"
            and not job.HasRelationships("DisplayAddress")):
        return False

    if (job["LocationAddressedQuestion"] == "No"
            and not job["B_LocationDescription"]):
        return False

    return True


def OwnershipStepComplete(job):
    # Do validation for email first so errors can be queued
    ValidateEmailAddress(job, "LE_ContactEmail")

    if job["LE_PreferredContactMethod"] == "Email" and not job["LE_ContactEmail"]:
        job.QueueBusinessErrorForColumn(GetMessage(this.dataArea, "BL00005"), "LE_ContactEmail",)

    # This step is hidden if the application is against an existing business
    if job["NewOrExistingBusiness"] == "Existing Business":
        return True

    # Copy Physical Address to Mailing Address if they are the same
    if job["LE_SameAddress"]:
        CopyOwnerPhysicalAddressToMailingAddress(this)

    # Check for data in mandatory fields
    details = [
        "LE_PhoneNumber",
        "LE_PreferredContactMethod",
    ]

    physicalAddressDetails = [
        "LE_PhysicalStreetAddress",
        "LE_PhysicalCountry",
        "LE_PhysicalStateProvince",
        "LE_PhysicalCityTown",
        "LE_PhysicalZipPostalCode"
    ]
    mailingAddressDetails = [
        "LE_MailingStreetAddress",
        "LE_MailingCountry",
        "LE_MailingStateProvince",
        "LE_MailingCityTown",
        "LE_MailingZipPostalCode",
    ]


    if job["LE_LicenseeType"] == "Individual":
        details += ["LE_FirstName", "LE_LastName"]
    else:
        # TODO: validate corporation data
        details += ["LE_LegalName", "LE_ContactName"]

    for detail in details:
        if not job[detail]:
            return False

    if job["LE_LicenseeType"] == "Private Corporation":
        for stakeholder in job.related["Stakeholder"]:
            # Set the Percentage Interest value to 0 if no value is entered
            if not stakeholder["PercentageInterest"]:
                stakeholder["PercentageInterest"] = 0

            details = ["Name", "RelationshipType"]
            for detail in details:
                if not stakeholder[detail]:
                    return False

    if job['LE_PhysicalAddressType'] == 'Civic':
        for detail in physicalAddressDetails:
            if not job[detail]:
                return False
    elif job['LE_PhysicalAddressType'] == "Other / International":
        if not job['LE_PhysicalAddress']:
            return False
    else:
        return False

    if job['LE_MailingAddressType'] == 'Civic':
        for detail in mailingAddressDetails:
            if not job[detail]:
                return False
    elif job['LE_MailingAddressType'] == "Other / International":
        if not job['LE_MailingAddress']:
            return False
    else:
        return False

    return True


def QuestionnaireStepComplete(job):
    if RelateLicenseTypesFromQuestionnaire(job):
        return True

    QueueBusinessError(GetMessage(this.dataArea, "BL00006"))
    RaiseQueuedErrors()
    return False


def LicenseTypesStepComplete(job):
    if not job.HasRelationships("LicenseType"):
        return False

    if not ValidateSingleVehicleAndEventTypes(
            job, job.related["LicenseType"], "LicenseType"):
        return False

    # Check for any existing license types on the business
    if job["NewOrExistingBusiness"] == "Existing Business":
        currentLicenseTypes = job.related["LicenseType"]
        business = job.onlyRelated["Business"]

        # Only check for any License Types currently related
        for license in business.related["License"]:
            businessLicenseType = license.onlyRelated["LicenseType"]
            if businessLicenseType in currentLicenseTypes:
                GetDuplicateLicenseTypes(job, license, businessLicenseType)

    if job.HasRelationships("ParentLicense"):
        ValidateTaxiChild(job, job.onlyRelated["LicenseType"], "LicenseType", "ParentLicense")

    return True


def LicenseTypeDetailsStepComplete(job):
    license_types = job.related["LicenseType"] or []

    # Check Event details prior to checking existing license types.
    hasEventType = any(bool(t["IsEvent"]) for t in license_types)
    if hasEventType:
        if not (job["EventStartDate"] and job["EventEndDate"] and job["EventLocation"]):
            return False
        elif job["EventEndDate"] < job["EventStartDate"]:
            job.QueueBusinessErrorForColumn(
                GetMessage(this.dataArea, "BL00007"),
                "EventEndDate",
            )

    # Check Vehicle details prior to checking existing license types.
    hasVehicleType = any(bool(t["IsVehicle"]) for t in license_types)
    if hasVehicleType:
        details = []

        if bool(job["ProvinceLicensePlateVisiblePy"]):
            details.append("ProvincialLicensePlateNumber")

        if bool(job["VINSerialNumberVisiblePy"]):
            details.append("VINSerialNumber")
            
        if bool(job["VehicleInformationVisiblePy"]):
            details.extend([
                "VehicleMake",
                "VehicleModel",
                "VehicleColour",
                "VehicleYear",
                "VehicleInsuranceExpiryDate",
            ])

        for detail in details:
            value = job[detail]
            if value is None or value == "":
                job.QueueBusinessErrorForColumn(
                    GetMessage(job.dataArea, "OTT00243"),
                    detail,
                )
                return False

        if not ValidateVehicleInformation(job, job["VINSerialNumber"]):
            return False

    hasTaxi = any(bool(t["IsTaxi"]) for t in license_types 
        if t["TaxiType"] in ("Taxicab Drivers License", "Taxi Plateholder License"))
    if hasTaxi:
        ValidateTaxiParentAndChild(job, job.onlyRelated["LicenseType"], "LicenseType", "ParentLicense")
        if not job.HasRelationships("ParentLicense"):
            return False
        if (job.onlyRelated["LicenseType"]["TaxiType"] == "Taxicab Drivers License" 
                and bindings["ProvincialDriversLicenseNumber"] is None):
            job.QueueBusinessErrorForColumn(
                    GetMessage(job.dataArea, "OTT00244"),
                    "ProvincialDriversLicenseNumber",
            )
            return False
        bindings["ParentLicenseQuestion"] = "Yes"
        job.related["TaxiLicense"] = list(job.related["Parent"])

    return True


def DocumentsStepComplete(job):
    # All uploaded documents must have a document type
    missingDocumentType = any(
        not doc.onlyRelated["DocumentType"]
        for doc in job.related["ApplicationDocument"]
    )
    if missingDocumentType:
        job.QueueBusinessErrorForEndPoint(
            GetMessage(this.dataArea, "BL00011"), "ApplicationDocument"
        )

    if missingDocumentType:
        return False

    # Check that all required document types have been uploaded
    if GetMissingChecklistDocTypes(job, True):
        return False

    # All uploaded documents must have a descriptio
    missingDescription = any(
        not doc["Description"] for doc in job.related["ApplicationDocument"]
    )
    if missingDescription:
        job.QueueBusinessErrorForEndPoint(
            GetMessage(this.dataArea, "BL00012"), "ApplicationDocument"
        )
    if missingDescription:
        return False

    return True


def GetDuplicateLicenseTypes(job, license, licenseType):
    # Logic ported from LMSBL.pkg_application.GetDuplicateLicenseTypes
    status = license["LicenseState"]
    error = False
    errorMessage = ""
    if status == "Expired":
        if licenseType["IsRenewable"]:
            if license["ExpirationDate"] + int(license["GracePeriod"]) > Date.Now():
                error = True
                errorMessage = (
                    GetMessage(this.dataArea, "BL00008").format(
                        licenseType["Name"]
                    )
                )

    elif status in ["Active", "Revoked", "Suspended"]:
        if licenseType["IsEvent"]:
            startDate = job["EventStartDate"]
            endDate = job["EventEndDate"]
            licenseStartDate = license["EventStartDate"]
            licenseEndDate = license["EventEndDate"]

            if not startDate or not endDate:
                return

            # This will return True if the dates overlap
            if not (licenseEndDate < startDate or licenseStartDate > endDate):
                error = True
                errorMessage = (
                    GetMessage(this.dataArea, "BL00009").format(
                        licenseType["Name"],
                        licenseStartDate.strftime("%B %d, %Y"),
                        licenseEndDate.strftime("%B %d, %Y")
                    )
                )
        else:
            error = True
            errorMessage = GetMessage(this.dataArea, "BL00010").format(
                licenseType["Name"]
            )

    if error:
        job.QueueBusinessErrorForEndPoint(errorMessage, "LicenseType")

def SetLanguage(job):
    if dataArea.language.code == "en":
        job["LanguagePreference"] = "English"
    elif dataArea.language.code == "fr-CA":
        job["LanguagePreference"] = "Français"


# -----------------------------------------------------------------------------
# MAIN - Step Navigation
#   Validate specific steps and perform actions on save or navigate
# -----------------------------------------------------------------------------
fromStep.isComplete = False
if fromStep.name == "GettingStarted":
    ValidateGettingStartedStep(this)
    RaiseQueuedErrors()
    fromStep.isComplete = True
elif fromStep.name == "Business":
    fromStep.isComplete = BusinessStepComplete(this)
elif fromStep.name == "Ownership":
    fromStep.isComplete = OwnershipStepComplete(this)
elif fromStep.name == "Questionnaire":
    fromStep.isComplete = QuestionnaireStepComplete(this)
elif fromStep.name == "LicenseTypes":
    SyncApplicationLicenseTypes(this)
    fromStep.isComplete = LicenseTypesStepComplete(this)
elif fromStep.name == "LicenseTypeDetails":
    fromStep.isComplete = LicenseTypeDetailsStepComplete(this)
elif fromStep.name == "Documents":
    fromStep.isComplete = DocumentsStepComplete(this)


UpdateDocumentChecklistItems(this)
if wizardSteps["Documents"].isComplete:
    wizardSteps["Documents"].isComplete = DocumentsStepComplete(this)

if toStep.name == "Finish":
    CheckStepCompleteness()
