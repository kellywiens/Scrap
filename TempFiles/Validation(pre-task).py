"""Contains validation methods for the LMS Product.

This module is meant to contain validation utilties and object
validation routine that would typically run in On-Row Change Scripts and
Pre-Save scripts. Action Buttons (and anything else) could also make use
of these routines.

"""
import re
import json
from datetime import datetime
from collections import Counter
from Posse.PythonModules.Core import GetMessage


regexEmailAddress = re.compile(r"^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$", re.I)
regexPostalCode = re.compile(r"^(\d{5}(-\d{4})?|[A-Z]\d[A-Z][ -]?\d[A-Z]\d)$", re.I)
regexTime = re.compile(r"^(?:\d|[01]\d|2[0-3]):[0-5]\d$")


def IsTimeValid(timeStr):
    """Validates whether a time string is in the correct format."""
    return bool(regexTime.match(timeStr))


def ValidChildLicense(dataArea, child, endPoint):
    if child.HasRelationships(endPoint):

        def Err(msg):
            child.QueueBusinessErrorForEndPoint(msg, endPoint)
            dataArea.RaiseQueuedErrors()

        parent = child.onlyRelated[endPoint]
        parentLicenseNumber = parent["ExternalFileNum"]
        if parent == child:
            Err("%s  cannot be its own parent." % (parentLicenseNumber))

        if child.HasRelationships("ChildLicense"):
            Err(
                "License %s is a parent license and cannot have a parent license \
                selected."
                % (child["ExternalFileNum"])
            )

        parentLicenseState = parent["LicenseState"]
        if parentLicenseState in ["Closed", "Revoked"]:
            Err(
                "License %s is %s and cannot be selected as a parent license."
                % (parentLicenseNumber, parentLicenseState.lower())
            )

        licenseType = child.onlyRelated["LicenseType"]
        renewable = licenseType["IsRenewable"]
        if parentLicenseState == "Expired" and (
            not renewable
            or parent["ExpirationDate"] + int(parent["GracePeriod"]) < datetime.now()
        ):
            Err(
                "License %s is expired and cannot be selected as a parent license."
                % (parentLicenseNumber)
            )

        if parent.HasRelationships(endPoint):
            Err(
                "License %s is already associated as a child license to %s and \
                cannot be selected as a parent license."
                % (parentLicenseNumber, parent.onlyRelated[endPoint]["ExternalFileNum"])
            )

        parentLicenseType = parent.onlyRelated["LicenseType"]
        if not parentLicenseType["IsAssociable"] or (
            renewable and not parentLicenseType["IsRenewable"]
        ):
            Err(
                "%s licenses cannot be selected as a parent license."
                % (parent["LicenseType"])
            )


def ValidateApplicationLicenseTypes(dataArea, jobId, businessId, appLicTypes):
    """
    Checks the application license types on a Business License Application
    job.  If any of them correspond with valid licenses on the business or have
    already been selected on the application, an error is queued.
    """
    if appLicTypes is not None:
        # Check for duplicate license type selections
        jobDuplicates = [i for i, x in list(Counter(appLicTypes).items()) if x > 1]
        if len(jobDuplicates) == 1:
            dataArea.QueueBusinessError(
                "The %s license type has already been " "selected." % jobDuplicates[0]
            )
        elif len(jobDuplicates) > 1:
            # This shouldn't happen, but it's here just in case
            dataArea.QueueBusinessError(
                "The following license types have "
                "already been selected: %s." % ", ".join(jobDuplicates)
            )

        # Check if the license types already exist on valid licenses on the business
        if businessId is not None:
            res = json.loads(
                str(
                    dataArea.ExecuteSql(
                        "BLGetDuplicateLicenseTypes",
                        JobId=jobId,
                        CheckAgainstApplication="N",
                        BusinessId=businessId,
                    )["LICTYPES"]
                )
            )
            existingLicenseTypes = [lt.encode("ascii", "ignore") for lt in res]
            businessDuplicates = []

            for appLicType in appLicTypes:
                if appLicType in existingLicenseTypes:
                    businessDuplicates.append(appLicType)

            if len(businessDuplicates) == 1:
                dataArea.QueueBusinessError(
                    "This Business already has a license for %s.  "
                    "Please select a different License Type." % businessDuplicates[0]
                )
            elif len(businessDuplicates) > 1:
                dataArea.QueueBusinessError(
                    "This Business already has licenses for the following: %s.  "
                    "Please select different License Types."
                    % ", ".join(businessDuplicates)
                )


def ValidateDataCondition(condition):
    """Validates the details on a o_DataCondition, including ensuring mandatory
    data have been entered

    Note: this method is intended only to be used to validate data condtions
    that utilize a related o_ObjectDefField.  It should NOT be used to validate
    data conditions that only use FieldName.
    """

    dataArea = condition.dataArea
    relatedField = condition.onlyRelated["ObjectDefField"]

    # Check for mandatory fields
    if not relatedField:
        condition.QueueBusinessErrorForEndPoint(
            "Please select a Field.", "ObjectDefField"
        )

    if not condition["Operator"]:
        condition.QueueBusinessErrorForColumn("Please select an Operator.", "Operator")

    # Check that the value entered matches the data type of the selected field
    if relatedField:
        configCache = dataArea.configCache
        columnDef = configCache.ColumnDefForId(relatedField["ColumnDefId"])
        dataType = columnDef.dataType.name

        def checkForCorrectValue(condition, expectedValueType="Value"):
            if expectedValueType == "Value" and condition["DateValue"]:
                condition.QueueBusinessErrorForColumn(
                    "The selected Field \
                        requires a Value, but a Date Value has been entered.",
                    "DateValue",
                )
            elif expectedValueType == "DateValue" and condition["Value"]:
                condition.QueueBusinessErrorForColumn(
                    "The selected Field \
                        requires a Date Value, but a Value has been entered.",
                    "Value",
                )

        if dataType == "char":
            checkForCorrectValue(condition)
            if not condition["Value"]:
                condition.QueueBusinessErrorForColumn(
                    "The selected Field \
                        requires a Value.",
                    "Value",
                )
        elif dataType == "number":
            checkForCorrectValue(condition)
            try:
                int(condition["Value"])
            except:
                condition.QueueBusinessErrorForColumn(
                    "The selected Field \
                        requires the Value to be a number.",
                    "Value",
                )
        elif dataType == "list":
            checkForCorrectValue(condition)
            if not condition["Value"] or len(condition["Value"]) > 100:
                condition.QueueBusinessErrorForColumn(
                    "The selected Field \
                        requires a Value no longer than 100 characters.",
                    "Value",
                )
        elif dataType == "boolean":
            checkForCorrectValue(condition)
            if condition["Value"] not in ["Y", "N"]:
                condition.QueueBusinessErrorForColumn(
                    """The selected Field \
                        requires the Value to be either "Y" or "N".""",
                    "Value",
                )
        elif dataType == "date":
            checkForCorrectValue(condition, "DateValue")
            if not condition["DateValue"]:
                condition.QueueBusinessErrorForColumn(
                    "The selected Field \
                        requires a Date Value.",
                    "DateValue",
                )


def IsEmailValid(emailAddress):
    """Validates whether an email address is in a correct format."""
    return bool(regexEmailAddress.match(emailAddress))


def IsPostalCodeValid(zipCode):
    """Validates whether a zip/postal code is in a correct format."""
    return bool(regexPostalCode.match(zipCode))


def ValidateMailingAddress(address):
    """Validate mandatory fields on the given o_CP_MailingAddress"""
    addressType = address["AddressType"]
    if not addressType:
        address.QueueBusinessErrorForColumn(
            GetMessage(address.dataArea, "MISC00076"), "AddressType"
        )
    elif addressType == "Other / International":
        if not address["OtherAddress"]:
            address.QueueBusinessErrorForColumn(
                GetMessage(address.dataArea, "MISC00077"), "OtherAddress"
            )
    else:
        if addressType == "Civic":
            if not address["StreetAddress"]:
                address.QueueBusinessErrorForColumn(
                    GetMessage(address.dataArea, "MISC00078"), "StreetAddress"
                )

        elif addressType == "PO Box":
            if not address["PO_PostOfficeBox"]:
                address.QueueBusinessErrorForColumn(
                    GetMessage(address.dataArea, "MISC00080"), "PO_PostOfficeBox"
                )

        elif addressType == "Rural Route":
            if not address["RR_RuralRouteIdentifier"]:
                address.QueueBusinessErrorForColumn(
                    GetMessage(address.dataArea, "MISC00081"), "RR_RuralRouteIdentifier"
                )

        elif addressType == "General Delivery":
            if not address["GD_GeneralDeliveryIndicator"]:
                address.QueueBusinessErrorForColumn(
                    GetMessage(address.dataArea, "MISC00083"),
                    "GD_GeneralDeliveryIndicator",
                )

        # Fields common to all address types other than "Other / International"
        if not address["CityTown"]:
            address.QueueBusinessErrorForColumn(
                GetMessage(address.dataArea, "MISC00084"), "CityTown"
            )
        if not address["ProvinceState"]:
            address.QueueBusinessErrorForColumn(
                GetMessage(address.dataArea, "MISC00085"), "ProvinceState"
            )
        if not address["Country"]:
            address.QueueBusinessErrorForColumn(
                GetMessage(address.dataArea, "MISC00086"), "Country"
            )

        postalCode = address["PostalCode"]
        if not postalCode:
            address.QueueBusinessErrorForColumn(
                GetMessage(address.dataArea, "MISC00087"), "PostalCode"
            )
        elif not IsPostalCodeValid(postalCode):
            address.QueueBusinessErrorForColumn(
                GetMessage(address.dataArea, "MISC00088"), "PostalCode"
            )


def ValidateSingleVehicleAndEventTypes(job, licenseTypes, endPoint):
    """Checks that a Business License Application carries at most one vehicle
    license type and at most one event license type.

    Returns True when the selection is valid.
    """
    selected = [lt for lt in licenseTypes or [] if lt is not None]
    vehicleNames = sorted(lt["Name"] for lt in selected if lt["IsVehicle"])
    eventNames = sorted(lt["Name"] for lt in selected if lt["IsEvent"])

    if len(vehicleNames) > 1:
        job.QueueBusinessErrorForEndPoint(
            GetMessage(job.dataArea, "OTT00233").format(", ".join(vehicleNames)),
            endPoint,
        )

    if len(eventNames) > 1:
        job.QueueBusinessErrorForEndPoint(
            GetMessage(job.dataArea, "OTT00234").format(", ".join(eventNames)),
            endPoint,
        )

    return len(vehicleNames) <= 1 and len(eventNames) <= 1

def ValidateVehicleInformation(job, vinSerialNumber):
    """Checks that a Business License Application's Vehicle Information requires
       all fields to be entered, as well as a check against the VIN/Serial Number to ensure that it is unique.

    Returns True when the selection is valid.
    """
    vinCount = 0

    # Check if the license types already exist on valid licenses on the business
    if vinSerialNumber is not None:
        vinCount  = job.dataArea.ExecuteSql(
                "BLGetDuplicateVINSerialNumbers",
                VINSerialNumber=vinSerialNumber,
            )

    if vinCount["VINSERIALNUMBERCOUNT"] > 1:
        job.QueueBusinessErrorForColumn(
            GetMessage(job.dataArea, "OTT00236"), "VINSerialNumber"
        )


    return vinCount["VINSERIALNUMBERCOUNT"] <= 1

def ValidateTaxiChild(job, licenseType, ltEndPoint, parentEndPoint):
    """Checks that a Business License Application's License Type has a 
        valid Taxi Parent License, and that the Taxi Parent License is of Active status.
    """
    if job.HasRelationships(parentEndPoint):

        parent = job.onlyRelated[parentEndPoint]
        parentLicenseType = parent.onlyRelated["LicenseType"]

        if parentLicenseType["LicenseState"] == "Active" and licenseType is not None:
            if parentLicenseType["TaxiType"] == "Taxi Broker License" and (not licenseType["IsTaxi"] or licenseType["TaxiType"] != "Taxicab Drivers License"):
                job.QueueBusinessErrorForEndPoint(
                    GetMessage(job.dataArea, "OTT00237"),
                    ltEndPoint
                )
            if parentLicenseType["TaxiType"] == "Taxicab Drivers License" and (not licenseType["IsTaxi"] or licenseType["TaxiType"] != "Taxi Plateholder License"):
                job.QueueBusinessErrorForEndPoint(
                    GetMessage(job.dataArea, "OTT00238"),
                    ltEndPoint
                )


def ValidateTaxiParentAndChild(job, licenseType, ltEndPoint, parentEndPoint):
    """Checks that a Business License Application's License Type has a 
        valid Taxi Parent and Child License Type, and that the Taxi Parent License is of Active status.
    """
    if job.HasRelationships(parentEndPoint):

        parent = job.onlyRelated[parentEndPoint]
        parentLicenseType = parent.onlyRelated["LicenseType"]

        if parent["LicenseState"] == "Active"  and licenseType is not None:
            if parentLicenseType["TaxiType"] == "Taxi Broker License" and (not licenseType["IsTaxi"] or licenseType["TaxiType"] != "Taxicab Drivers License"):
                job.QueueBusinessErrorForEndPoint(
                    GetMessage(job.dataArea, "OTT00237"),
                    ltEndPoint
                )
            if parentLicenseType["TaxiType"] == "Taxicab Drivers License" and (not licenseType["IsTaxi"] or licenseType["TaxiType"] != "Taxi Plateholder License"):
                job.QueueBusinessErrorForEndPoint(
                    GetMessage(job.dataArea, "OTT00238"),
                    ltEndPoint
                )
            if licenseType["TaxiType"] == "Taxicab Drivers License" and (not parentLicenseType["IsTaxi"] or parentLicenseType["TaxiType"] != "Taxi Broker License"):
                job.QueueBusinessErrorForEndPoint(
                    GetMessage(job.dataArea, "OTT00239"),
                    parentEndPoint
                )
            if licenseType["TaxiType"] == "Taxi Plateholder License" and (not parentLicenseType["IsTaxi"] or parentLicenseType["TaxiType"] != "Taxicab Drivers License"):
                job.QueueBusinessErrorForEndPoint(
                    GetMessage(job.dataArea, "OTT00240"),
                    parentEndPoint
                )
        elif parent["LicenseState"] != "Active":
            job.QueueBusinessErrorForEndPoint(
                GetMessage(job.dataArea, "OTT00241"),
                parentEndPoint
            )
    elif not job.HasRelationships(parentEndPoint) and licenseType["IsTaxi"] and licenseType["TaxiType"] in ["Taxicab Drivers License", "Taxi Plateholder License"]:
        job.dataArea.QueueBusinessError(
            GetMessage(job.dataArea, "OTT00242")
        )