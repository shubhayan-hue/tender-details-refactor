# Zoho CRM Structure Documentation

## Overview
Comprehensive documentation of the Zoho CRM data structure for AxiTrust's surety bond business. **Tracking is done at the Account level.**

---

## Table of Contents
1. [CRM Instance](#crm-instance)
2. [Organization Structure](#organization-structure)
3. [Core Modules](#core-modules)
4. [Accounts Module](#accounts-module)
5. [Deals Module](#deals-module)
6. [Contacts Module](#contacts-module)
7. [Leads Module](#leads-module)
8. [Tasks Module](#tasks-module)
9. [Custom Modules](#custom-modules)
10. [Relationships & Lookups](#relationships--lookups)
11. [Picklist Values Reference](#picklist-values-reference)

---

## CRM Instance

| Property | Value |
|----------|-------|
| **Datacenter** | Zoho India (`.in`) |
| **Auth URL** | `https://accounts.zoho.in/oauth/v2/token` |
| **API Base** | `https://www.zohoapis.in/crm/v2` |
| **Total Modules** | 47 |
| **Total Users** | 20 |

---

## Organization Structure

### Roles Hierarchy
| Role | Reports To | Description |
|------|------------|-------------|
| CXO | - | Top level management |
| Manager | CXO | Middle management |
| Underwritter | CXO | Risk underwriting team |
| Sales Team | CXO | Sales representatives |

### Profiles
| Profile | Description |
|---------|-------------|
| Administrator | Full access to all modules and settings |
| Standard | All permissions except admin privileges |

### Key Users
| Name | Role | User ID |
|------|------|---------|
| Shilpa Singh | CXO | `977830000000409001` |
| Aditya Tulsian | CXO | `977830000000568001` |
| Rajeev Chari | CXO | `977830000000483001` |
| Preeti Karn | Manager | `977830000000490001` |
| Kanika Pundir | Sales Team | `977830000004737001` |
| Manisha Arputharaj | Sales Team | `977830000004859001` |

---

## Core Modules

| Category | Modules |
|----------|---------|
| **Core Business** | Accounts, Contacts, Deals, Leads |
| **Activities** | Tasks, Events (Meetings), Calls, Notes |
| **Custom** | Tenders, Alliances, Beneficiary, Mkt - Campaign Activities |
| **Sales Operations** | Quotes, Sales Orders, Invoices, Products |
| **Support** | Cases, Solutions |
| **Marketing** | Campaigns |
| **Junction Tables** | Deals_X_Accounts, Campaigns_X_Contacts, Campaigns_X_Accounts |

---

## Accounts Module

> **Primary Tracking Entity** - All business tracking is done at the Account level.

### Standard Fields
| Field Label | API Name | Type |
|-------------|----------|------|
| Account Name* | `Account_Name` | text |
| Account Owner | `Owner` | ownerlookup |
| Phone | `Phone` | phone |
| Website | `Website` | website |
| Parent Account | `Parent_Account` | lookup → Accounts |

### Custom Fields (🔧)
| Field Label | API Name | Type | Options |
|-------------|----------|------|---------|
| **Account Name Unique Key** | `Account_Name_Unique_Key` | text | Deduplication key |
| **SDR Assigned** | `SDR_Assigned` | userlookup | Sales rep assignment |
| **Stage** | `Stage` | picklist | 14 options |
| Company PAN | `Company_PAN` | text | |
| Company Email | `Company_Email_Address` | email | |
| Entity Type | `Entity_Type` | picklist | 6 options |
| Dataset | `Dataset` | picklist | 7 options |
| Annual Turnover | `Annual_Turnover` | picklist | 7 options |
| Company Type | `Company_Type` | picklist | 5 options |
| Business Type | `Company_Type1` | picklist | 5 options |
| Industry | `industry1` | picklist | 26 options |
| Rating Category | `Rating_category` | picklist | 25 options |
| Lost Category | `Lost_Category` | picklist | 7 options |
| Lost Sub-category | `Lost_Sub_category` | picklist | 28 options |
| Lost Level | `Lost_Level` | picklist | 3 options |
| Outreach Channel | `Outreach_Channel` | multiselectpicklist | 4 options |
| BG Rates | `BG_Rates` | text | |
| BG Type | `BG_Type` | picklist | 4 options |
| BG Usage | `BG_Usage` | picklist | 3 options |
| Cibil Score | `Cibile_Score` | text | Note: typo in API name |
| Have Requirement? | `Have_a_current_requirement` | picklist | 3 options |
| Using Surety Bond | `Using_Surety_Bond` | picklist | 3 options |
| Meeting Date | `Meeting_date` | date | |
| Follow-up Date | `Follow_up_Date` | date | |
| Whatsapp Group Created | `Whatsapp_group_created` | picklist | 3 options |
| Pre Assessment | `Subform_11` | subform | Document uploads |
| Post Assessment | `Bond_Document` | subform | Bond documents |
| Street | `Street` | text | |
| City | `City` | text | |
| State | `State` | text | |
| Pin Code | `Pin_Code` | text | |
| Country | `Contry` | text | Note: typo in API name |

---

## Deals Module

### Standard Fields
| Field Label | API Name | Type |
|-------------|----------|------|
| Deal Name* | `Deal_Name` | text |
| Stage* | `Stage` | picklist (34 options) |
| Account Name | `Account_Name` | lookup → Accounts |
| Contact Name | `Contact_Name` | lookup → Contacts |
| Amount | `Amount` | currency |
| Closing Date | `Closing_Date` | date |
| Probability | `Probability` | integer |

### Key Custom Fields (🔧)
| Field Label | API Name | Type | Options/Notes |
|-------------|----------|------|---------------|
| **Bond Value** | `Bond_Value1` | currency | Actual bond amount |
| **Sales Type** | `Sales_Type` | picklist | 9 options (see below) |
| **Channel** | `Channel` | picklist | 5 options |
| Insurer | `Insurer_Name` | picklist | 13 insurers |
| Broker Name | `Broker_Name` | picklist | 28 brokers |
| Dataset | `Dataset` | picklist | 8 options |
| Lead Source | `Axi_Lead_Source` | picklist | 17 options |
| Bond Type | `Bond_Type` | picklist | 9 options |
| Underwriting Status | `Underwriting_Status` | picklist | 10 options |
| Bond Start Date | `Bond_Start_Date` | datetime | |
| Bond End Date | `Bond_End_Date` | date | |
| Premium % | `Premium` | double | |
| Policy No | `Policy_No` | text | |
| Beneficiary | `Beneficiary1` | picklist | 216 beneficiaries |
| Beneficiary State | `State` | picklist | 37 states |
| Alliance Name | `Alliance_Name` | lookup → Alliances | |

### Ownership Fields
| Field Label | API Name | Type |
|-------------|----------|------|
| Deal Owner | `Owner` | ownerlookup |
| Secondary Owner | `Co_owner` | userlookup |
| Structuring Owner | `Structuring_Owner` | userlookup |
| Underwriting Owner | `Underwriting_Owner` | userlookup |

### Financial Fields
| Field Label | API Name | Type |
|-------------|----------|------|
| Underwriting Fees | `Underwriting_Fees` | currency |
| Axitrust Commission | `Commission_Insurer` | currency |
| Issuance Fees | `Platform_Technology_Fees` | currency |
| Advisory Fees | `Advisory_Fees` | currency |
| Discounted Amount | `Discounted_Amount` | currency |
| Broker Commission Amount | `Broker_Commission_Amount` | currency |

### Sales Types
| Sales Type | Full Name | Pipeline |
|------------|-----------|----------|
| PL | Platform | Bond Issuance |
| UWPL | Underwriting + Platform | Bond Issuance |
| CO | Co-origination | Bond Issuance |
| COPL | Co-origination + Platform | Bond Issuance |
| COUWPL | Co-origination + UW + Platform | Bond Issuance |
| UW | Underwriting | Risk Analysis |

### Channels
| Channel | Description |
|---------|-------------|
| Direct | Direct customer acquisition |
| Indirect | Through partners/brokers |
| Insurer | Through insurance companies |

### Pipelines
1. **Risk Analysis Pipeline** - Contains UW (underwriting) deals
2. **Bond Issuance Pipeline** - Contains PL and CO variant deals

### Layouts
1. Standard - Default deal layout
2. Beneficiary Layout - For beneficiary-focused deals
3. Subscription Pipeline - For subscription deals

---

## Contacts Module

### Standard Fields
| Field Label | API Name | Type |
|-------------|----------|------|
| First Name | `First_Name` | text |
| Last Name* | `Last_Name` | text |
| Full Name | `Full_Name` | text |
| Account Name | `Account_Name` | lookup → Accounts |
| Email | `Email` | email |
| Mobile | `Mobile` | phone |
| Lead Source | `Lead_Source` | picklist (16 options) |

### Custom Fields (🔧)
| Field Label | API Name | Type | Options |
|-------------|----------|------|---------|
| Designation | `Designation1` | picklist | 10 options |
| Stage | `Stage` | picklist | 10 options |
| Priority | `Priority` | picklist | 6 options |
| Outreach Status | `Outreach_Status` | picklist | 7 options |
| Enrichment Status | `Enrichment_Status` | picklist | 7 options |
| Email Validation | `Email_Validation` | picklist | 5 options |
| Dataset | `Dataset` | picklist | 8 options |
| Surety Bond Understanding | `Surety_Bond_Understanding` | picklist | 4 options |
| Lost Category | `Lost_Category` | picklist | 9 options |
| Lost Sub-category | `Lost_Sub_category` | picklist | 26 options |
| Loss Level | `Loss_Level` | picklist | 3 options |

---

## Leads Module

### Standard Fields
| Field Label | API Name | Type |
|-------------|----------|------|
| First Name | `First_Name` | text |
| Last Name* | `Last_Name` | text |
| Company | `Company` | text |
| Email | `Email` | email |
| Phone | `Phone` | phone |
| Lead Status | `Lead_Status` | picklist (11 options) |
| Industry | `Industry` | picklist (26 options) |

### Key Custom Fields (🔧)
| Field Label | API Name | Type | Options |
|-------------|----------|------|---------|
| Lead Source | `Axi_Lead_Source` | picklist | 16 options |
| Data Source | `Dataset` | picklist | 9 options |
| Broker Name | `Broker_Name` | picklist | 7 options |
| Entity Type | `Entity_Type` | picklist | 6 options |
| Sale Type | `Sale_Type` | picklist | 6 options |
| Priority/ICP | `Priority_ICP` | picklist | 4 options |
| Channel | `Channel` | picklist | 3 options |
| Bond Value | `Bond_Value` | currency | |
| Estimated Exposure | `Estimated_Exposure` | currency | |
| Cohort | `Cohort` | picklist | 4 options |
| Lost Category | `Lost_Category` | picklist | 9 options |
| Lost Sub-category | `Lost_Sub_category` | picklist | 26 options |
| Priority | `Priority` | picklist | 7 options |
| Bond Type | `Bond_Type` | picklist | 9 options |
| Company PAN | `Axi_Company_PAN` | text | |
| Company Type | `Company_Type` | picklist | 5 options |
| Turnover | `Turnover` | picklist | 10 options |

### Layouts
1. Standard
2. Lead Layout

---

## Tasks Module

### Standard Fields
| Field Label | API Name | Type |
|-------------|----------|------|
| Subject* | `Subject` | text |
| Due Date | `Due_Date` | date |
| Contact Name | `Who_Id` | lookup → Contacts |
| Related To | `What_Id` | lookup → (polymorphic) |
| Status | `Status` | picklist (5 options) |
| Priority | `Priority` | picklist (5 options) |
| Task Owner | `Owner` | ownerlookup |

### Custom Fields (🔧)
| Field Label | API Name | Type |
|-------------|----------|------|
| Tender Value | `Tender_Value` | text |
| Award Date | `Award_Date` | date |
| Beneficiary | `Beneficiary` | text |
| Enrichment Status | `Enrichment_Status` | text |
| Tender Status | `Tender_Status` | picklist (4 options) |

### Linking Tasks to Accounts
Use `What_Id` with `$se_module` to link:
```
What_Id: ACCOUNT_ID
$se_module: Accounts
```

---

## Custom Modules

### Tenders (Custom)
Tracks tender information linked to contractors.

| Field | API Name | Type |
|-------|----------|------|
| Tender ID* | `Name` | text |
| Contractor | `Contractor` | lookup → Accounts |
| Beneficiary Name | `Beneficiary_Name` | text |
| Award Date | `Award_Date` | date |
| Tender Amount | `Tender_Amount` | currency |
| Contact Person | `Contact_Person` | lookup → Contacts |

### Alliances (Custom)
Tracks partnership and alliance relationships.

| Field | API Name | Type | Options |
|-------|----------|------|---------|
| Alliance Name* | `Name` | text | |
| Stage | `Insurer_Stages` | picklist | 6 options |
| Alliance Type | `Category` | multiselectpicklist | 11 options |
| Priority | `Priority` | picklist | 7 options |
| Sub Stage | `Sub_Stage` | picklist | 5 options |
| Account | `Account` | lookup → Accounts | |
| Primary POC Name | `Primary_POC_Name` | text | |
| Primary Phone | `Primary_Phone` | phone | |
| Secondary POC Name | `Secondary_POC_Name` | text | |
| Secondary Phone | `Secondary_Phone` | phone | |

### Beneficiary (Custom)
Tracks beneficiary information for bonds.

| Field | API Name | Type | Options |
|-------|----------|------|---------|
| Beneficiary Name* | `Name` | text | |
| Beneficiary Stage | `Beneficiary_Stage` | picklist | 6 options |
| Primary POC Name | `Primary_POC_Name` | text | |
| Primary POC Email | `Primary_POC_Email` | email | |
| Primary POC Phone | `Primary_POC_Phone_No` | phone | |
| Secondary POC Name | `Secondary_POC_Name` | text | |
| Secondary POC Email | `Secondary_POC_Email` | email | |

### Mkt - Campaign Activities (Custom)
Tracks marketing campaign engagement.

| Field | API Name | Type | Options |
|-------|----------|------|---------|
| Name* | `Name` | text | |
| Drip Date | `Drip_Date` | date | |
| Event Type | `Event_Type` | picklist | 8 options |
| Contact | `Contact` | lookup → Contacts | |
| Account | `Account` | lookup → Accounts | |
| MKT Campaigns | `MKT_Campaigns` | lookup → Campaigns | |
| Email Sent | `Email_Sent` | picklist | 3 options |
| Email Delivered | `Email_Delivered` | picklist | 3 options |
| Clicked | `Clicked` | picklist | 3 options |
| Open | `Open` | picklist | 3 options |
| Replied | `Replied` | picklist | 3 options |

---

## Relationships & Lookups

### Primary Relationships
| From Module | Field | To Module | Type |
|-------------|-------|-----------|------|
| Contacts | `Account_Name` | Accounts | Many-to-One |
| Deals | `Account_Name` | Accounts | Many-to-One |
| Deals | `Contact_Name` | Contacts | Many-to-One |
| Deals | `Alliance_Name` | Alliances | Many-to-One |
| Deals | `Partner_Referral_Name` | Accounts | Many-to-Many (junction) |
| Tenders | `Contractor` | Accounts | Many-to-One |
| Tenders | `Contact_Person` | Contacts | Many-to-One |
| Tasks | `What_Id` | (polymorphic) | Many-to-One |
| Notes | `Parent_Id` | (polymorphic) | Many-to-One |

### Junction Tables
| Junction Table | Links |
|----------------|-------|
| Deals_X_Accounts | Deals ↔ Accounts (Partner Referral) |
| Campaigns_X_Contacts | Campaigns ↔ Contacts |
| Campaigns_X_Accounts | Campaigns ↔ Accounts |
| Contacts_X_Mkt_Cam | Contacts ↔ Campaign Activities |

### Polymorphic Lookups
Fields like `What_Id` (Tasks) and `Parent_Id` (Notes) can link to multiple modules. Use `$se_module` parameter to specify target module.

---

## Picklist Values Reference

### Account Stage (14 options)
Used for tracking account progression through sales funnel.

### Deal Stage (34 options)
Spans multiple pipelines:
- Risk Analysis Pipeline stages
- Bond Issuance Pipeline stages
- Key stage: **Closed Won** (completed deals)

### Sales Type (9 options)
| Value | Pipeline | Description |
|-------|----------|-------------|
| PL | Bond Issuance | Platform |
| UWPL | Bond Issuance | Underwriting + Platform |
| CO | Bond Issuance | Co-origination |
| COPL | Bond Issuance | Co-origination + Platform |
| COUWPL | Bond Issuance | Co-origination + UW + Platform |
| UW | Risk Analysis | Underwriting only |

### Channel (5 options)
| Value | Description |
|-------|-------------|
| Direct | Direct customer acquisition |
| Indirect | Through partners/brokers |
| Insurer | Through insurance companies |

### Entity Type (6 options)
Company legal entity classification.

### Industry (26 options)
Industry categorization for accounts.

### Lost Category / Lost Sub-category
Tracks reasons for lost deals/accounts:
- Lost Category: 7-9 options depending on module
- Lost Sub-category: 26-28 options with detailed reasons
- Loss Level: 3 options for severity

---

## API Field Naming Notes

> **Important**: Some API field names contain typos that must be used exactly as-is:
> - `Cibile_Score` (not Cibil_Score)
> - `Contry` (not Country)
> - `Underwritter` (role name, not Underwriter)

---

*Last Updated: January 18, 2026*
