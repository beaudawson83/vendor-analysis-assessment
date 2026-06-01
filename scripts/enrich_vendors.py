#!/usr/bin/env python3
"""Enrich the raw vendor list with Department, Description, Suggestion, Confidence.

Input : input/vendors_raw.csv  (386 vendors)
Output: output/vendors_enriched.csv

Enrichment is indexed by CSV row order (the user requires preserving vendor order),
which avoids any mojibake-encoded vendor-name string-matching issues in the source.
The cost column is passed through as a string to preserve full precision.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT_PATH = ROOT / "input" / "vendors_raw.csv"
OUTPUT_PATH = ROOT / "output" / "vendors_enriched.csv"

ALLOWED_DEPARTMENTS = {
    "Engineering", "Facilities", "G&A", "Legal", "M&A", "Marketing",
    "SaaS", "Product", "Professional Services", "Sales", "Support", "Finance",
}
ALLOWED_SUGGESTIONS = {"Terminate", "Consolidate", "Optimize"}
ALLOWED_CONFIDENCE = {"HIGH", "MED", "LOW"}

# Vendors flagged as one-time / non-recurring spend (mainly M&A transaction costs).
# Their cost must be excluded from any recurring-savings math.
NON_RECURRING_VENDORS = {
    "Houlihan Lokey Advisors, Llc",
    "Ss&C Intralinks Inc",
    "Rsm Uk Corporate Finance Llp",
}

# (Department, Description, Suggestion, Confidence) in input/vendors_raw.csv order.
# Clusters that drive "Consolidate":
#   audit/tax/advisory firms (BDO, RSM, Grant Thornton, PwC, Crowe, Eurofast, ...)
#   coworking/serviced offices (TOG, WeWork, Zagrebtower, Innovent, Common Desk, ...)
#   medical/health insurance (Aetna, Bupa x2, Cigna, Care Health, ICICI, Allianz, Mercer)
#   telecoms (Telefonica x2, Hrvatski Telekom, Telemach, BT, Vodafone, T-Mobile, Starhub, ...)
#   recruiters (Mason Frank, Technet, Cedar, Integrated Personnel, Info Edge, HR Solution x2)
#   sales intelligence (LinkedIn, Cognism, Lusha, 6Sense, Outreach)
#   monitoring/observability (Papertrail, SolarWinds, UptimeRobot)
#   Apple devices across regions (UK/AU/IE/AMER), shipping (DHL x2, FedEx, Parcelforce)
#   entity admin / registered agents (Intertrust, Acclime x2, Capitol Services)
#   Croatian occupational-health clinics (Specijalisticka Ordinacija x2, Dr. Novacki, P.P., Stampar)
# "Terminate" applies to one-off events/restaurants/hotels, deal-only vendors (Intralinks,
# Houlihan Lokey, Vector Capital) post-close, and tiny micro-spend redundancies.
ENRICHMENT: list[tuple[str, str, str, str]] = [
    # 1  Salesforce Uk Ltd-Uk
    ("SaaS", "Salesforce CRM platform (UK contracting entity); primary system of record for sales and customer data.", "Optimize", "HIGH"),
    # 2  Navan (Tripactions Inc)
    ("G&A", "Navan (formerly TripActions) corporate travel & expense management platform; UK/EU billing entity.", "Consolidate", "HIGH"),
    # 3  Bdo Llp
    ("Professional Services", "BDO LLP UK statutory audit, tax and advisory; one of several Big-4/mid-tier audit firms (BDO/RSM/GT/PwC/Crowe).", "Consolidate", "HIGH"),
    # 4  Tog Uk Properties Limited
    ("Facilities", "The Office Group (TOG) — London serviced office / flex workspace; one of several coworking providers.", "Consolidate", "HIGH"),
    # 5  Cloudcrossing Bvba
    ("Engineering", "Belgian cloud/IT services reseller (BVBA); likely AWS/Azure managed-services or licensing partner. — unconfirmed (modified name); verify scope with seller.", "Optimize", "LOW"),
    # 6  Zagrebtower D.O.O.
    ("Facilities", "Zagrebtower — Class-A office tower in Zagreb, Croatia; primary Croatia office lease.", "Consolidate", "HIGH"),
    # 7  Innovent Spaces Private Limited
    ("Facilities", "Innovent Spaces — Indian coworking / serviced offices provider; one of several APAC workspace providers.", "Consolidate", "HIGH"),
    # 8  Weking D.O.O.
    ("Facilities", "Croatian workspace / office services provider (D.O.O.); likely secondary Zagreb office or coworking site. — verify with seller", "Consolidate", "LOW"),
    # 9  Jensten Insurance Brokers
    ("G&A", "Jensten — UK commercial insurance broker placing company P&C / liability cover.", "Consolidate", "HIGH"),
    # 10 Gpt Space & Co
    ("Facilities", "GPT Space — serviced office / flex workspace provider; sits in the broader coworking cluster.", "Consolidate", "MED"),
    # 11 Aetna Life And Casualty Ltd
    ("G&A", "Aetna international employee medical insurance carrier; part of the multi-carrier insurance cluster.", "Consolidate", "HIGH"),
    # 12 Rsm Uk Corporate Finance Llp
    ("M&A", "RSM UK Corporate Finance — sell-side / buy-side M&A advisory; engaged for the transaction.", "Terminate", "HIGH"),
    # 13 Amazon Web Services Llc
    ("Engineering", "AWS — primary public-cloud infrastructure (US LLC contracting entity).", "Optimize", "HIGH"),
    # 14 Telefonica Global Services Gmbh
    ("G&A", "Telefónica Global Services — enterprise telecom / WAN / mobile carrier; part of the multi-telecom cluster.", "Consolidate", "HIGH"),
    # 15 Hr Solution International Gmbh
    ("G&A", "HR Solution International (DE) — international payroll / EOR services; duplicated with the Swiss AG entity.", "Consolidate", "HIGH"),
    # 16 4I Advisory Services
    ("Professional Services", "4i Advisory Services — India-based tax/finance/compliance advisory; sits with the audit/advisory cluster. Sister entity '4i Management Consulting Pvt Ltd' (row 71) implies an ongoing advisory relationship. — verify if engagement is transaction-related", "Consolidate", "MED"),
    # 17 Bisley Law Ltd
    ("Legal", "Bisley Law — UK boutique commercial law firm; one of many external counsel relationships.", "Consolidate", "HIGH"),
    # 18 Infosys
    ("Professional Services", "Infosys — Indian IT services / managed-services / implementation partner.", "Optimize", "HIGH"),
    # 19 Big Frontier Pty Ltd (Cult Of Monday)
    ("Marketing", "Cult of Monday (Big Frontier) — Australian brand / creative / marketing agency.", "Optimize", "MED"),
    # 20 Harmonic Group Limited
    ("Professional Services", "Harmonic Group — UK consultancy (organisational/management advisory); generic external advisor. — verify with seller", "Consolidate", "LOW"),
    # 21 Wework Singapore Pte. Ltd.
    ("Facilities", "WeWork Singapore — coworking / serviced offices; APAC presence in the multi-coworking cluster.", "Consolidate", "HIGH"),
    # 22 Cloud Technology Solutions Ltd
    ("Engineering", "Cloud Technology Solutions (CTS) — UK Google Cloud / Workspace reseller and migration partner.", "Optimize", "HIGH"),
    # 23 Navan, Inc
    ("G&A", "Navan (US Inc.) — corporate T&E platform; duplicate billing entity with Navan UK row.", "Consolidate", "HIGH"),
    # 24 Tmforum
    ("Marketing", "TM Forum — telecom industry standards / membership body; industry presence and frameworks.", "Consolidate", "HIGH"),
    # 25 Linkedin Ireland Limited
    ("Sales", "LinkedIn (IE) — Sales Navigator / Recruiter licensing; part of the sales-intelligence cluster.", "Optimize", "HIGH"),
    # 26 Kimble Applications Ltd
    ("SaaS", "Kimble (now Kantata) — Professional Services Automation (PSA) for service-delivery firms.", "Optimize", "HIGH"),
    # 27 Sage Uk Limited
    ("Finance", "Sage UK — accounting / ERP software; finance back-office system.", "Optimize", "HIGH"),
    # 28 Grant Thornton
    ("Professional Services", "Grant Thornton — audit / tax / advisory; overlaps BDO/RSM/PwC in the audit cluster.", "Consolidate", "HIGH"),
    # 29 Sveučilište U Zagrebu, Studentski Centar
    ("G&A", "University of Zagreb Student Centre — Croatian student-contract labour intermediary (cheap student staffing).", "Consolidate", "MED"),
    # 30 Ss&C Intralinks Inc
    ("M&A", "SS&C Intralinks — virtual data room used for the M&A diligence process.", "Terminate", "HIGH"),
    # 31 Veniture D.O.O.
    ("Professional Services", "Croatian business / startup advisory firm (Veniture D.O.O.); small ad-hoc consultancy.", "Optimize", "LOW"),
    # 32 Accutrainee Limited
    ("Legal", "Accutrainee — UK trainee-solicitor secondment programme; legal-team trainee labour.", "Consolidate", "HIGH"),
    # 33 Mason Frank International Ltd
    ("G&A", "Mason Frank — Salesforce-specialist recruitment agency; part of the multi-recruiter cluster.", "Consolidate", "HIGH"),
    # 34 Houlihan Lokey Advisors, Llc
    ("M&A", "Houlihan Lokey — investment-bank M&A advisor; deal-related engagement.", "Terminate", "HIGH"),
    # 35 Vector Capital Management Lp
    ("M&A", "Vector Capital — tech-focused private-equity firm; transaction-related advisory / management fees.", "Terminate", "MED"),
    # 36 Hubspot Ireland Limited
    ("SaaS", "HubSpot — CRM / marketing-automation; overlaps materially with Salesforce.", "Consolidate", "HIGH"),
    # 37 Nefron - Obrt Za Poslovne Usluge
    ("Professional Services", "Croatian sole-trader (obrt) providing general business / accounting / admin services.", "Optimize", "LOW"),
    # 38 Planful, Inc.
    ("Finance", "Planful — FP&A / corporate-planning SaaS for budgeting and forecasting.", "Optimize", "HIGH"),
    # 39 Cognism Limited
    ("Sales", "Cognism — B2B contact / sales-intelligence data; overlaps with Lusha and 6sense.", "Consolidate", "HIGH"),
    # 40 Uberflip
    ("Marketing", "Uberflip — content-experience platform for marketing.", "Optimize", "HIGH"),
    # 41 Agram Life Osiguranje D.O.O.
    ("G&A", "Agram Life — Croatian life-insurance carrier; part of the employee-benefits insurance cluster.", "Consolidate", "HIGH"),
    # 42 Google Ireland Limited
    ("SaaS", "Google (IE) — Google Workspace and/or Google Ads billing entity.", "Optimize", "HIGH"),
    # 43 Zuric I Partneri Odvjetnicko Drustvo D.O.O.
    ("Legal", "Žurić i Partneri — Croatian corporate law firm; local outside counsel.", "Consolidate", "HIGH"),
    # 44 Care Health Insurance Company Limited
    ("G&A", "Care Health — Indian retail/group medical insurer; part of the multi-region health-insurance cluster.", "Consolidate", "HIGH"),
    # 45 New Star Networks(Nsn)
    ("G&A", "New Star Networks — UK business telecom / VoIP / connectivity provider.", "Consolidate", "MED"),
    # 46 Bupa- Supplier
    ("G&A", "Bupa — UK private medical insurance carrier; overlaps Bupa Australia / Aetna / Cigna.", "Consolidate", "HIGH"),
    # 47 Shree Info System Solutions Pvt Ltd
    ("Engineering", "Shree Info System Solutions — Indian IT-services / MSP / hardware supplier.", "Optimize", "MED"),
    # 48 Technet It Recruitment
    ("G&A", "TechNet IT — UK technology recruitment agency; part of the multi-recruiter cluster.", "Consolidate", "HIGH"),
    # 49 Mightyhive Ltd
    ("Marketing", "MightyHive (now Media.Monks) — programmatic-media / paid-digital agency.", "Optimize", "HIGH"),
    # 50 Cedar Recruitment Ltd
    ("G&A", "Cedar Recruitment — UK finance/HR recruitment agency; part of the multi-recruiter cluster.", "Consolidate", "HIGH"),
    # 51 Eurofast International Ltd-Greec
    ("Professional Services", "Eurofast — Greek-HQ regional accounting/tax/advisory across SE-Europe; sits with the audit cluster.", "Consolidate", "HIGH"),
    # 52 Hrvatski Telekom D.D.
    ("G&A", "Hrvatski Telekom (HT, DT-owned) — Croatian fixed/mobile telecom; part of multi-telecom cluster.", "Consolidate", "HIGH"),
    # 53 Sodexo Svc India Private Limited
    ("G&A", "Sodexo India — meal-voucher / employee-benefit cards programme.", "Optimize", "HIGH"),
    # 54 Peakon Aps
    ("G&A", "Peakon (now Workday Peakon Employee Voice) — engagement-survey platform.", "Optimize", "HIGH"),
    # 55 Plus Your Business Ltd
    ("Marketing", "UK social / digital-marketing consultancy (Google-ecosystem focus).", "Optimize", "LOW"),
    # 56 Benefit Systems D.O.O.
    ("G&A", "Benefit Systems Croatia — MultiSport-style gym/wellness employee benefit programme.", "Optimize", "HIGH"),
    # 57 Smart Group Services D.O.O.
    ("Professional Services", "Croatian generic business-services D.O.O.; ad-hoc service provider.", "Optimize", "LOW"),
    # 58 Jones Lang Lasalle (Nsw) Pty Ltd
    ("Facilities", "JLL (NSW) — Australian commercial real-estate / leasing agent.", "Consolidate", "HIGH"),
    # 59 Workato, Inc.
    ("SaaS", "Workato — iPaaS / SaaS integration & automation platform.", "Optimize", "HIGH"),
    # 60 Konzum Plus D.O.O.
    ("Facilities", "Konzum — Croatian supermarket chain; office groceries / kitchen supplies.", "Optimize", "HIGH"),
    # 61 Westbrook Advisers
    ("Professional Services", "Westbrook Advisers — UK boutique advisory (tax/finance); sits with the audit cluster.", "Consolidate", "LOW"),
    # 62 Work Easy Space Solutions Private Limited
    ("Facilities", "Work Easy Space — Indian coworking / serviced office; part of the workspace cluster.", "Consolidate", "HIGH"),
    # 63 Taxstudio, Ltd.
    ("Professional Services", "Taxstudio — boutique UK tax advisory; overlaps with main audit firms.", "Consolidate", "HIGH"),
    # 64 Pingo D.O.O.
    ("Professional Services", "Croatian small-business services D.O.O. (Pingo); unspecified ad-hoc supplier.", "Optimize", "LOW"),
    # 65 Magazin Raunalni Sistemi D.O.O.
    ("Engineering", "'Magazin Računalni Sistemi' — Croatian IT-hardware / computer-equipment retailer.", "Optimize", "HIGH"),
    # 66 Tp Prime D.O.O.
    ("Professional Services", "Croatian D.O.O. (TP Prime) — small specialist services supplier; nature uncertain.", "Optimize", "LOW"),
    # 67 Granttree Limited
    ("Professional Services", "GrantTree — UK R&D-tax-credit / innovation-funding consultancy.", "Optimize", "HIGH"),
    # 68 Cigna Sg
    ("G&A", "Cigna Singapore — APAC employee medical insurance carrier; part of insurance cluster.", "Consolidate", "HIGH"),
    # 69 Collards Chartered Accountants
    ("Professional Services", "Collards — UK chartered accountants; small-firm audit / accounts work.", "Consolidate", "HIGH"),
    # 70 Bupa Australia
    ("G&A", "Bupa Australia — local Australian private health-insurance carrier; in insurance cluster.", "Consolidate", "HIGH"),
    # 71 4I Management Consulting Private Limited
    ("Professional Services", "4i Management Consulting India — sister of 4i Advisory; consolidate within 4i and audit cluster.", "Consolidate", "HIGH"),
    # 72 Grad Zagreb, Gradski Ured Za Prostorno Uređenje,..
    ("Facilities", "City of Zagreb Office for Spatial Planning — municipal planning/permits fees for the Zagreb office.", "Optimize", "HIGH"),
    # 73 Bijeli Pijesak Obrt Za Poslovno Savjetovanje
    ("Professional Services", "'Bijeli Pijesak' — Croatian sole-trader business-advisory; small consultancy.", "Optimize", "MED"),
    # 74 Ramiro D.O.O.
    ("Professional Services", "Croatian D.O.O. (Ramiro) — small services supplier; specific function unclear.", "Optimize", "LOW"),
    # 75 Visalogic Limited
    ("G&A", "Visalogic — UK corporate immigration / visa-sponsorship services for mobile employees.", "Optimize", "MED"),
    # 76 Poles Ltd - Hanbury Manor
    ("G&A", "Hanbury Manor (Marriott resort, Hertfordshire) — corporate offsite / event venue.", "Terminate", "HIGH"),
    # 77 Shoff Darby Companies
    ("G&A", "Shoff Darby — Connecticut insurance brokerage; US employee-benefits / commercial cover.", "Consolidate", "HIGH"),
    # 78 Emerge Development Consultancy Ltd
    ("G&A", "Emerge Development — UK leadership/coaching/L&D consultancy.", "Optimize", "MED"),
    # 79 Performancepro
    ("G&A", "PerformancePro — performance-review / HR-management software.", "Optimize", "MED"),
    # 80 Microsoft Ireland Operations Limited
    ("SaaS", "Microsoft (IE) — M365 / Azure / Windows licensing.", "Optimize", "HIGH"),
    # 81 Catering Muring
    ("Facilities", "Croatian office catering supplier (Muring); routine in-office food service.", "Consolidate", "HIGH"),
    # 82 Omonia D.O.O.
    ("Professional Services", "Croatian D.O.O. (Omonia) — small services supplier; specific function unclear.", "Optimize", "LOW"),
    # 83 Outreach Corporation
    ("Sales", "Outreach.io — sales-engagement / sequencing platform.", "Consolidate", "HIGH"),
    # 84 Cbre Limited
    ("Facilities", "CBRE — commercial real-estate / property-management broker.", "Consolidate", "HIGH"),
    # 85 Studentski Centar - Split
    ("G&A", "Student Centre Split — Croatian student-contract labour intermediary; duplicates Zagreb/Karlovac centres.", "Consolidate", "MED"),
    # 86 The Guardian
    ("Marketing", "The Guardian — UK news media; ad placements or recruitment-ad spend.", "Terminate", "MED"),
    # 87 Intertrust Singapore Corporate Services Pte Ltd - Csc
    ("G&A", "Intertrust / CSC Singapore — corporate-secretarial / entity-admin services for APAC subsidiary.", "Consolidate", "HIGH"),
    # 88 Goto Technologies Uk Limited
    ("SaaS", "GoTo (LogMeIn) — GoToMeeting/GoToConnect remote-work and IT-support tooling.", "Consolidate", "HIGH"),
    # 89 Hrsolution International Ag
    ("G&A", "HR Solution International AG (Swiss entity) — duplicate of the German HR-Solution GmbH; consolidate to one.", "Consolidate", "HIGH"),
    # 90 Trello
    ("SaaS", "Trello — Atlassian-owned kanban tool; overlaps Jira/Confluence — fold into Atlassian estate.", "Consolidate", "HIGH"),
    # 91 Obrt Sjaj Sunca
    ("Facilities", "Croatian sole-trader (obrt 'Sjaj Sunca') — likely office cleaning / maintenance service.", "Optimize", "LOW"),
    # 92 Telefónica Compras Electrónicas S.L.
    ("G&A", "Telefónica e-procurement (Spain) entity — Telefónica telecom services billing; consolidate with global Telefónica.", "Consolidate", "HIGH"),
    # 93 Allianz Australia Workers' Compensation (Victoria) Limited
    ("G&A", "Allianz Australia workers-compensation (Victoria) — statutory workers-comp cover.", "Consolidate", "HIGH"),
    # 94 Icici Lombard Gic Ltd
    ("G&A", "ICICI Lombard — Indian general-insurance carrier (health/property/liability).", "Consolidate", "HIGH"),
    # 95 Mosaic Concept D.O.O.
    ("Marketing", "Croatian creative / design / marketing studio (Mosaic Concept D.O.O.).", "Optimize", "LOW"),
    # 96 Limes Plus D.O.O.
    ("Professional Services", "Limes Plus — Croatian audit / accounting / tax-advisory firm.", "Consolidate", "MED"),
    # 97 Mercer Limited
    ("G&A", "Mercer — global HR / benefits / retirement consulting and insurance broking.", "Consolidate", "HIGH"),
    # 98 Acclime Corporate Services
    ("G&A", "Acclime — APAC corporate-services / entity-admin / company-secretary firm.", "Consolidate", "HIGH"),
    # 99 Green Commute Initiative
    ("G&A", "Green Commute Initiative — UK cycle-to-work salary-sacrifice benefit administrator.", "Optimize", "HIGH"),
    # 100 Tattu Manchester Limited
    ("G&A", "Tattu (Manchester) — restaurant; team dinner / corporate event spend.", "Terminate", "HIGH"),
    # 101 Athlete Service Ltd
    ("G&A", "Athlete Service — wellness / fitness / employee-benefits provider (UK).", "Optimize", "LOW"),
    # 102 Amazon Web Services Inc.
    ("Engineering", "AWS (US Inc. entity) — duplicate AWS contracting entity vs. AWS LLC; consolidate billing.", "Consolidate", "HIGH"),
    # 103 Telemach Hrvatska D.O.O.
    ("G&A", "Telemach Croatia — cable/internet/telecom carrier; in multi-telecom cluster.", "Consolidate", "HIGH"),
    # 104 Acclime Usa, Inc
    ("G&A", "Acclime USA — US arm of Acclime corporate-services; consolidate with Acclime APAC.", "Consolidate", "HIGH"),
    # 105 Centar Za Sigurnost D.O.O.
    ("Facilities", "'Security Centre' — Croatian physical-security / guarding / access-control provider.", "Optimize", "HIGH"),
    # 106 Profi Bar D.O.O.
    ("Facilities", "Croatian café/bar supplier 'Profi Bar' — office coffee / refreshments.", "Optimize", "MED"),
    # 107 Pricewaterhousecoopers Llp
    ("Professional Services", "PwC — Big-4 audit/tax/advisory; one of several audit/advisory relationships.", "Consolidate", "HIGH"),
    # 108 Pinnacle Partnership Ca
    ("Professional Services", "Pinnacle Partnership Chartered Accountants — UK small-firm accountancy.", "Consolidate", "HIGH"),
    # 109 The Virtual Legal Counsel Ltd
    ("Legal", "The Virtual Legal Counsel — UK fractional-GC / outsourced in-house counsel.", "Consolidate", "HIGH"),
    # 110 Australian Payroll Professionals Pty Ltd
    ("G&A", "Australian Payroll Professionals — outsourced Australian payroll bureau.", "Optimize", "HIGH"),
    # 111 Inter Continental Chennai Mahabalipuram Resort
    ("G&A", "InterContinental Chennai resort — corporate offsite / event venue (India).", "Terminate", "HIGH"),
    # 112 Jetbrains S.R.O.
    ("Engineering", "JetBrains — IntelliJ/PyCharm/WebStorm IDE licences for engineering.", "Optimize", "HIGH"),
    # 113 Crowe Horwath Revizija D.O.O.
    ("Professional Services", "Crowe Horwath Croatia — statutory audit for Croatian entity; sits with audit cluster.", "Consolidate", "HIGH"),
    # 114 Puducherry Backwater Resort Private Limited
    ("G&A", "Puducherry Backwater Resort — Indian offsite venue / corporate event spend.", "Terminate", "HIGH"),
    # 115 Orionw Llc
    ("Professional Services", "OrionW LLC — small US advisory/consulting firm; ad-hoc engagement.", "Optimize", "LOW"),
    # 116 Adobe Systems Software
    ("SaaS", "Adobe — Creative Cloud / Acrobat licences for design and document workflows.", "Optimize", "HIGH"),
    # 117 Common Desk, Llc
    ("Facilities", "Common Desk — US coworking provider; part of the workspace cluster.", "Consolidate", "HIGH"),
    # 118 Hep Elektra D.O.O.
    ("Facilities", "HEP Elektra — Croatian electricity utility for the Zagreb / Split offices.", "Optimize", "HIGH"),
    # 119 Zivi Napitak D.O.O.
    ("Facilities", "'Živi Napitak' — Croatian beverage / juice supplier for office kitchen.", "Optimize", "MED"),
    # 120 Gym4You D.O.O.
    ("G&A", "Gym4You — Croatian gym-membership employee benefit.", "Optimize", "HIGH"),
    # 121 Aha! Labs Inc
    ("Product", "Aha! — product roadmap / strategy / ideas-management software.", "Optimize", "HIGH"),
    # 122 Apple Retail Uk Ltd
    ("Engineering", "Apple Retail UK — MacBook / iPhone hardware procurement (UK).", "Consolidate", "HIGH"),
    # 123 Kryterion, Inc.
    ("G&A", "Kryterion — online certification proctoring / exams platform.", "Optimize", "HIGH"),
    # 124 Npm Inc
    ("Engineering", "npm Inc (GitHub) — npm private registry / Enterprise subscription for JS dependencies.", "Optimize", "HIGH"),
    # 125 Pinsent Masons Mpillay Llp
    ("Legal", "Pinsent Masons MPillay — Singapore arm of Pinsent Masons; APAC corporate counsel.", "Consolidate", "HIGH"),
    # 126 Calm Achiever(A Unit Of Mohsin Ali Vakil)
    ("G&A", "Calm Achiever — Indian wellness/coaching provider (sole-trader unit); employee well-being.", "Optimize", "LOW"),
    # 127 Pluxee India Private Limited
    ("G&A", "Pluxee India (ex-Sodexo Benefits & Rewards) — meal/benefits vouchers; consolidates with Sodexo India.", "Consolidate", "HIGH"),
    # 128 O'Donnell Salzano Lawyers
    ("Legal", "O'Donnell Salzano — Australian law firm; local outside counsel.", "Consolidate", "HIGH"),
    # 129 Papertrail Inc
    ("Engineering", "Papertrail (SolarWinds) — cloud log aggregation; overlaps SolarWinds/UptimeRobot observability stack.", "Consolidate", "HIGH"),
    # 130 Sniper Systems And Solutions Private Limited
    ("Engineering", "Sniper Systems & Solutions — Indian IT-systems integrator / hardware & networking reseller.", "Optimize", "MED"),
    # 131 Trocadero (London) Hotel Ltd
    ("G&A", "Trocadero (London) Hotel — corporate stay / event venue.", "Terminate", "HIGH"),
    # 132 Semrush Inc
    ("Marketing", "SEMrush — SEO / SEM / competitive-intel marketing platform.", "Optimize", "HIGH"),
    # 133 Golubica Parking D.O.O.
    ("Facilities", "Golubica Parking — Croatian car-park operator (office parking).", "Optimize", "HIGH"),
    # 134 Vodafone (Australian)
    ("G&A", "Vodafone Australia — mobile carrier; in multi-telecom cluster.", "Consolidate", "HIGH"),
    # 135 Ikea Hrvatska D.O.O.
    ("Facilities", "IKEA Croatia — office furniture / fit-out purchases.", "Optimize", "HIGH"),
    # 136 Orcola D.O.O.
    ("Professional Services", "Croatian D.O.O. (Orcola) — small unidentified services supplier.", "Optimize", "LOW"),
    # 137 Info Edge India Limited
    ("G&A", "Info Edge (Naukri.com) — Indian recruitment job-board / employer subscription.", "Consolidate", "HIGH"),
    # 138 Grad Split
    ("Facilities", "City of Split — municipal taxes / permits / fees for the Split office.", "Optimize", "HIGH"),
    # 139 T-Mobile
    ("G&A", "T-Mobile — mobile carrier; in multi-telecom cluster.", "Consolidate", "HIGH"),
    # 140 Akton D.O.O.
    ("Professional Services", "Croatian D.O.O. (Akton) — small unidentified services supplier.", "Optimize", "LOW"),
    # 141 Bureau Veritas Croatia D.O.O.
    ("G&A", "Bureau Veritas Croatia — testing / inspection / ISO-certification body.", "Optimize", "HIGH"),
    # 142 Cici Prudential Life Insurance Co. Ltd.
    ("G&A", "ICICI Prudential Life — Indian group-life insurance for employees.", "Consolidate", "HIGH"),
    # 143 Ncc Services Limited
    ("Engineering", "NCC Group — cybersecurity testing / pen-test / managed security services.", "Optimize", "MED"),
    # 144 Smartsheet Inc.
    ("SaaS", "Smartsheet — work / project management spreadsheets; overlaps Jira/Trello/Asana.", "Consolidate", "HIGH"),
    # 145 Good Game Global D.O.O.
    ("Marketing", "Croatian 'Good Game Global' — marketing/branding/events agency.", "Optimize", "LOW"),
    # 146 Garaža Firule D.O.O.
    ("Facilities", "Garaža Firule — parking garage in Split (employee/visitor parking).", "Optimize", "MED"),
    # 147 Crossland
    ("Legal", "Crossland Employment Solicitors — UK boutique employment law firm.", "Consolidate", "MED"),
    # 148 It London
    ("Engineering", "'IT London' — UK SMB IT-support / MSP for office endpoints.", "Optimize", "MED"),
    # 149 Terrapinn Holdings Ltd
    ("Marketing", "Terrapinn — B2B conference / trade-show organiser; sponsorship or booth spend.", "Terminate", "HIGH"),
    # 150 Elemental Life Solutions Llp
    ("G&A", "Elemental Life Solutions — Indian wellness / employee-benefits LLP.", "Optimize", "LOW"),
    # 151 United Flow Ltd (The Goodness Project)
    ("G&A", "The Goodness Project — UK workplace wellness / yoga / mindfulness sessions.", "Terminate", "MED"),
    # 152 Mcburneys Charted Accountants
    ("Professional Services", "McBurneys Chartered Accountants — UK small-firm accountancy.", "Consolidate", "HIGH"),
    # 153 Cleverland Winery Resort
    ("G&A", "Cleverland Winery Resort — offsite / corporate event venue.", "Terminate", "HIGH"),
    # 154 Ag Grid Ltd
    ("Engineering", "AG Grid — JavaScript data-grid component library / enterprise licence.", "Optimize", "HIGH"),
    # 155 Lusha
    ("Sales", "Lusha — sales-contact / prospecting data; overlaps Cognism and 6sense.", "Consolidate", "HIGH"),
    # 156 My Foodiverse Llp
    ("Facilities", "MyFoodiverse — Indian office-catering / corporate-food provider.", "Optimize", "MED"),
    # 157 4Imprint Direct Ltd
    ("Marketing", "4imprint — promotional / branded merchandise (swag).", "Consolidate", "HIGH"),
    # 158 City Pantry Ltd
    ("Facilities", "City Pantry (Just Eat for Business) — UK office-catering ordering platform.", "Consolidate", "HIGH"),
    # 159 Stipe Piric
    ("Professional Services", "Croatian individual contractor (Stipe Pirić) — freelance services or expense reimbursement.", "Terminate", "LOW"),
    # 160 Office Move London
    ("Facilities", "Office Move London — one-off commercial office relocation services.", "Terminate", "HIGH"),
    # 161 Pink Ribbon Shop
    ("Marketing", "Pink Ribbon Shop — breast-cancer-awareness merchandise / corporate-gifting spend.", "Terminate", "MED"),
    # 162 Starhub Ltd (Supplier)
    ("G&A", "Starhub — Singapore telecom carrier; in multi-telecom cluster.", "Consolidate", "HIGH"),
    # 163 N S Shastri And Co
    ("Professional Services", "N.S. Shastri & Co — Indian chartered accountants.", "Consolidate", "HIGH"),
    # 164 John Smith
    ("Professional Services", "Individual payee 'John Smith' — likely a contractor or expense reimbursement.", "Terminate", "LOW"),
    # 165 Fabiola Thistlewhaite
    ("Professional Services", "Individual contractor / consultant (Fabiola Thistlewhaite); ad-hoc engagement.", "Terminate", "LOW"),
    # 166 Hp Inc Uk Limited
    ("Engineering", "HP UK — laptop / workstation / printer hardware procurement.", "Optimize", "HIGH"),
    # 167 Cision Pr Newswire
    ("Marketing", "Cision PR Newswire — press-release distribution & media-monitoring.", "Optimize", "HIGH"),
    # 168 George Anchor
    ("Professional Services", "Individual contractor / payee 'George Anchor'; ad-hoc engagement or expense.", "Terminate", "LOW"),
    # 169 Yoxel, Inc
    ("SaaS", "Yoxel — Salesforce <-> Gmail/Calendar sync & sales-activity capture.", "Optimize", "MED"),
    # 170 Grt Hotels And Resorts P Ltd
    ("G&A", "GRT Hotels (India) — corporate stay / event spend.", "Terminate", "HIGH"),
    # 171 Apple Pty Ltd
    ("Engineering", "Apple Australia — Mac/iPhone hardware procurement (AU).", "Consolidate", "HIGH"),
    # 172 Slack Technologies Limited
    ("SaaS", "Slack — workplace messaging / collaboration.", "Optimize", "HIGH"),
    # 173 G S Notary Public Limited
    ("Legal", "G S Notary Public — UK notary services (document apostille / certification).", "Optimize", "HIGH"),
    # 174 Apple Distribution International Ltd
    ("Engineering", "Apple (IE) — App Store / Apple services billing entity; consolidate with Apple regional rows.", "Consolidate", "HIGH"),
    # 175 Porezno Savjetništvo Tuk D.O.O.
    ("Professional Services", "Porezno Savjetništvo Tuk — Croatian tax-advisory firm.", "Consolidate", "HIGH"),
    # 176 Susan Lee
    ("Professional Services", "Individual contractor / payee 'Susan Lee'; ad-hoc engagement.", "Terminate", "LOW"),
    # 177 Ansar Madovic
    ("Professional Services", "Individual contractor / payee 'Ansar Madović' (Croatian); ad-hoc engagement.", "Terminate", "LOW"),
    # 178 Radius Group, Inc
    ("Professional Services", "Radius Group — small US advisory / business-services firm.", "Terminate", "LOW"),
    # 179 Aquila Remete D.O.O.
    ("Professional Services", "Croatian D.O.O. (Aquila Remete) — small unidentified services supplier.", "Terminate", "LOW"),
    # 180 Clime India Private Limited
    ("G&A", "Clime India — Indian corporate-services / compliance provider (potentially Acclime-affiliated).", "Consolidate", "LOW"),
    # 181 Golden Mean, Inc
    ("Professional Services", "Generic US Inc. (Golden Mean) — small consulting / services supplier.", "Terminate", "LOW"),
    # 182 Paint & Fun Vl. Martina Milkova Nikolova
    ("G&A", "Croatian 'Paint & Fun' — painting/team-building social event provider.", "Terminate", "MED"),
    # 183 Carrington Communications
    ("Marketing", "Carrington Communications — UK PR / communications agency.", "Terminate", "MED"),
    # 184 Crayond Digital Private Limited
    ("Marketing", "Crayond — Indian digital / product-design agency.", "Terminate", "MED"),
    # 185 Studentski Centar Karlovac
    ("G&A", "Student Centre Karlovac — Croatian student-contract labour intermediary; duplicates Zagreb/Split.", "Consolidate", "MED"),
    # 186 Lajnap Comedy Booking D.O.O.
    ("G&A", "Croatian comedy / entertainment booking agency — company-event entertainment.", "Terminate", "HIGH"),
    # 187 British Telecommunications
    ("G&A", "BT — UK fixed-line / broadband / business telecom; in multi-telecom cluster.", "Consolidate", "HIGH"),
    # 188 Etm Concessions Ltd
    ("G&A", "ETM Group — UK restaurant/bar group; corporate-dining / event venue spend.", "Terminate", "MED"),
    # 189 Radisson Grt - Unit Of Hotels & Resorts Pvt Ltd
    ("G&A", "Radisson GRT (Chennai) — hotel stay / event venue spend.", "Terminate", "HIGH"),
    # 190 Ariba Inc
    ("SaaS", "SAP Ariba — procurement / supplier-management network.", "Optimize", "HIGH"),
    # 191 Chamiers Recreation Club
    ("G&A", "Chamiers Recreation Club (Chennai) — corporate club membership / events.", "Terminate", "MED"),
    # 192 Quadrant Law Llc
    ("Legal", "Quadrant Law — Singapore law firm; APAC outside counsel.", "Consolidate", "HIGH"),
    # 193 Docusign
    ("SaaS", "DocuSign — e-signature platform.", "Optimize", "HIGH"),
    # 194 Inside Edge Novated Leasing
    ("G&A", "Inside Edge — Australian novated car-lease salary-sacrifice provider.", "Optimize", "HIGH"),
    # 195 Rhea D.O.O.
    ("Professional Services", "Croatian D.O.O. (Rhea) — small unidentified services supplier.", "Optimize", "LOW"),
    # 196 P S Recreation Club
    ("G&A", "Recreation-club membership (India) — employee club access.", "Terminate", "MED"),
    # 197 Fastspring
    ("Finance", "FastSpring — merchant-of-record for digital-product sales / billing.", "Optimize", "HIGH"),
    # 198 Dsv Solutions A/S
    ("G&A", "DSV — Danish global freight forwarder / logistics.", "Optimize", "HIGH"),
    # 199 Curzon Green Solicitors
    ("Legal", "Curzon Green Solicitors — UK law firm; outside counsel.", "Consolidate", "HIGH"),
    # 200 Icare Nsw
    ("G&A", "icare NSW — statutory workers-compensation insurer (New South Wales).", "Consolidate", "HIGH"),
    # 201 Thomas Mansfield Solicitors Limited
    ("Legal", "Thomas Mansfield — UK employment-law specialist solicitors.", "Consolidate", "HIGH"),
    # 202 Amazon.Co.Uk
    ("G&A", "Amazon UK — ad-hoc office supplies / incidentals procurement.", "Optimize", "HIGH"),
    # 203 Backoffice Associates
    ("SaaS", "BackOffice Associates (now Syniti) — data-quality / data-migration software.", "Optimize", "MED"),
    # 204 Oladi D.O.O.
    ("Professional Services", "Croatian D.O.O. (Oladi) — small unidentified services supplier.", "Terminate", "LOW"),
    # 205 Integrated Personnel Services
    ("G&A", "Integrated Personnel Services — Indian staffing / recruitment agency.", "Consolidate", "HIGH"),
    # 206 Müller Trgovina Zagreb D.O.O.
    ("Facilities", "Müller Croatia — drogerie / personal-care retailer; office supplies & kitchen consumables.", "Optimize", "HIGH"),
    # 207 Lunch Nutrition D.O.O.
    ("Facilities", "Lunch Nutrition — Croatian daily office-lunch / catering service.", "Consolidate", "HIGH"),
    # 208 Winmaxi Tours & Travels
    ("G&A", "Winmaxi Tours & Travels — Indian travel agency; overlaps with Navan T&E.", "Consolidate", "MED"),
    # 209 Digitalna Produkcija J.D.O.O.
    ("Marketing", "Croatian digital-media / video production studio.", "Terminate", "MED"),
    # 210 Computershare-Caboodle Technology Limited
    ("G&A", "Caboodle (Computershare) — UK employee-benefits / salary-sacrifice platform.", "Optimize", "HIGH"),
    # 211 Allianz Wa
    ("G&A", "Allianz Western Australia workers-compensation cover; in insurance cluster.", "Consolidate", "HIGH"),
    # 212 Trending Technology Services Gmbh
    ("Engineering", "German IT-services / contractor (Trending Technology Services GmbH); small engagement.", "Optimize", "LOW"),
    # 213 Godaddy.Com, Llc
    ("Engineering", "GoDaddy — domain registrar & DNS.", "Consolidate", "HIGH"),
    # 214 Time Out Group
    ("Marketing", "Time Out — city-lifestyle media; advertising / sponsorship spend.", "Terminate", "MED"),
    # 215 Raiffeisenbank Austria D.D.
    ("Finance", "Raiffeisenbank (Croatia) — corporate bank fees / banking services.", "Optimize", "HIGH"),
    # 216 Galop-Prijevoz D.O.O.
    ("Facilities", "Galop-Prijevoz — Croatian passenger-transport / staff shuttle provider.", "Optimize", "MED"),
    # 217 Lane Ip Limited
    ("Legal", "Lane IP — UK trademark / IP-prosecution law firm.", "Consolidate", "HIGH"),
    # 218 Urbani Eventi D.O.O.
    ("G&A", "Urbani Eventi — Croatian event-management agency for company events.", "Terminate", "MED"),
    # 219 Smashing Media Ag
    ("Engineering", "Smashing Magazine — front-end-dev conferences / book / membership.", "Terminate", "HIGH"),
    # 220 Epignosis Llc
    ("G&A", "Epignosis (TalentLMS) — learning-management system for employee training.", "Optimize", "HIGH"),
    # 221 Croatia Airlines
    ("G&A", "Croatia Airlines — direct flight bookings outside the Navan platform.", "Consolidate", "HIGH"),
    # 222 Bb Football Scouting J.D.O.O.
    ("G&A", "Croatian 'BB Football Scouting' J.D.O.O. — sponsorship / team-building activity.", "Terminate", "LOW"),
    # 223 Boe Croatia D.O.O.
    ("Professional Services", "Croatian D.O.O. (BOE Croatia) — small unidentified services supplier.", "Terminate", "LOW"),
    # 224 Potomac D.O.O.
    ("Professional Services", "Croatian D.O.O. (Potomac) — small unidentified services supplier.", "Terminate", "LOW"),
    # 225 President Hotel And Tower Co., Ltd
    ("G&A", "President Hotel — corporate stay / event venue spend.", "Terminate", "HIGH"),
    # 226 Friends Sports Club
    ("G&A", "Friends Sports Club — recreation-club membership / team event spend.", "Terminate", "MED"),
    # 227 The Cycle Gap Adyar
    ("G&A", "The Cycle Gap (Adyar, Chennai) — bicycle retailer; likely cycle-to-work benefit purchases.", "Terminate", "MED"),
    # 228 Apple - Amer
    ("Engineering", "Apple Americas — hardware procurement (US entity); consolidate Apple billing globally.", "Consolidate", "HIGH"),
    # 229 Klg - Kalra Legal Group
    ("Legal", "Kalra Legal Group — Indian corporate / commercial law firm.", "Consolidate", "HIGH"),
    # 230 Kilgannon & Partners Llp
    ("Legal", "Kilgannon & Partners — UK/IE solicitors (commercial/recruitment law).", "Consolidate", "MED"),
    # 231 Uk Postbox Limited
    ("G&A", "UK Postbox — virtual-mailbox / mail-scanning service for registered address.", "Optimize", "HIGH"),
    # 232 Catering Ivić D.O.O.
    ("Facilities", "Catering Ivić — Croatian event/office catering supplier.", "Consolidate", "HIGH"),
    # 233 Blink Events
    ("G&A", "Blink Events — UK event-production agency.", "Terminate", "MED"),
    # 234 Grafo-Jan
    ("Marketing", "Grafo-Jan — Croatian print shop (collateral, business cards, posters).", "Optimize", "MED"),
    # 235 Mesa Verde
    ("G&A", "Mesa Verde restaurant — corporate dinner / event venue spend.", "Terminate", "MED"),
    # 236 Pixsy Inc
    ("Legal", "Pixsy — automated image-copyright monitoring / claim recovery.", "Terminate", "HIGH"),
    # 237 Dun & Bradstreet D.O.O.
    ("G&A", "Dun & Bradstreet Croatia — business-credit / KYC data subscription.", "Optimize", "HIGH"),
    # 238 Induslaw
    ("Legal", "IndusLaw — Indian corporate / commercial law firm.", "Consolidate", "HIGH"),
    # 239 Trans-Agram Obrt Za Dostavu
    ("G&A", "Croatian sole-trader delivery / courier service (Trans-Agram).", "Optimize", "MED"),
    # 240 Landu Law Solicitors
    ("Legal", "Landu Law Solicitors — UK boutique law firm.", "Consolidate", "HIGH"),
    # 241 Arena Center Zagreb D.O.O.
    ("G&A", "Arena Centar Zagreb — shopping/event venue; team-event or office-incidentals spend.", "Terminate", "MED"),
    # 242 Obrt Za Ugostiteljstvo Mirakul
    ("Facilities", "Croatian hospitality sole-trader (Mirakul) — catering / event-food supplier.", "Consolidate", "MED"),
    # 243 Oakberry Jr D.O.O.
    ("Facilities", "Oakberry açai bowls (Croatian franchisee) — office snacks / perks.", "Terminate", "MED"),
    # 244 Tau On-Line D.O.O.
    ("Engineering", "Croatian D.O.O. 'Tau On-Line' — small IT / online services supplier.", "Terminate", "LOW"),
    # 245 Magic Mountain Saloon
    ("G&A", "Magic Mountain Saloon — bar/restaurant; team event spend.", "Terminate", "HIGH"),
    # 246 Hotel Zonar
    ("G&A", "Hotel Zonar — hotel stay / event venue spend.", "Terminate", "HIGH"),
    # 247 Roto Dinamic D.O.O.
    ("Facilities", "Roto Dinamic — Croatian wholesale / FMCG distributor; office kitchen / supplies.", "Optimize", "MED"),
    # 248 Tm Forum
    ("Marketing", "TM Forum (duplicate billing of row 24); consolidate to a single TM Forum membership.", "Consolidate", "HIGH"),
    # 249 Marvie Hotel - Krupa D.O.O.
    ("G&A", "Marvie Hotel (Split) — hotel stay / event venue spend.", "Terminate", "HIGH"),
    # 250 Merchandise Ltd
    ("Marketing", "'Merchandise Ltd' — branded swag / promo-product supplier; overlaps 4imprint.", "Consolidate", "MED"),
    # 251 Yellow Submarine D.O.O.
    ("Professional Services", "Croatian D.O.O. (Yellow Submarine) — small unidentified services supplier.", "Terminate", "LOW"),
    # 252 Streamlinereforms Inc
    ("Professional Services", "Streamline Reforms Inc — small US compliance/process consultancy.", "Terminate", "LOW"),
    # 253 Make And Grow Ltd
    ("G&A", "'Make And Grow' — UK creative-workshops / L&D / team-development provider.", "Terminate", "LOW"),
    # 254 Obiteljski Hoteli D.O.O.
    ("G&A", "'Obiteljski Hoteli' (Family Hotels Croatia) — hotel stay / event spend.", "Terminate", "HIGH"),
    # 255 Rudan D.O.O.
    ("G&A", "Croatian 'Rudan' — restaurant / event venue spend.", "Terminate", "MED"),
    # 256 Entrio Tehnologije D.O.O.
    ("G&A", "Entrio — Croatian event-ticketing platform; team-event ticket spend.", "Terminate", "MED"),
    # 257 Vivat Fina Vina D.O.O.
    ("G&A", "Vivat Fina Vina — Croatian wine retailer; corporate gifting / events.", "Terminate", "HIGH"),
    # 258 Figma, Inc.
    ("Product", "Figma — interface design / collaboration tool.", "Optimize", "HIGH"),
    # 259 E-Disti D.O.O.
    ("G&A", "Croatian D.O.O. (E-Disti) — small distribution / logistics supplier.", "Terminate", "LOW"),
    # 260 Greencell Express Private Limited
    ("G&A", "Greencell Express — Indian logistics / courier service.", "Terminate", "MED"),
    # 261 Edwardian Pastoria Hotels Ltd (The Londoner)
    ("G&A", "The Londoner (Edwardian Hotels) — hotel stay / event venue spend.", "Terminate", "HIGH"),
    # 262 Tiganda J.D.O.O.
    ("Professional Services", "Croatian J.D.O.O. (Tiganda) — small unidentified services supplier.", "Terminate", "LOW"),
    # 263 Franklin, Gringer & Cohen, P.C.
    ("Legal", "Franklin, Gringer & Cohen — US employment / commercial law firm.", "Consolidate", "HIGH"),
    # 264 Blitz - Cinestar D.O.O.
    ("G&A", "Blitz CineStar — Croatian cinema chain; team-event / corporate movie tickets.", "Terminate", "HIGH"),
    # 265 Lancefield Bus Service
    ("Facilities", "Lancefield Bus Service — UK private bus / staff transport service.", "Terminate", "MED"),
    # 266 Super Odredište D.O.O.
    ("G&A", "Croatian 'Super Odredište' (Super Destination) — travel/events agency.", "Terminate", "LOW"),
    # 267 Pmi Global Operations Center
    ("G&A", "Project Management Institute — PMP / certification fees and L&D.", "Optimize", "HIGH"),
    # 268 Student Packers & Movers
    ("Facilities", "Indian 'Student Packers & Movers' — relocation / removals service.", "Terminate", "MED"),
    # 269 Del Posto D.O.O.
    ("G&A", "Del Posto (Croatia) — restaurant; team event / dinner spend.", "Terminate", "MED"),
    # 270 Inicijativa Centar Za Edukaciju
    ("G&A", "Croatian Centre for Education Initiative — training / certification programme.", "Terminate", "MED"),
    # 271 Niva Transport J.D.O.O.
    ("G&A", "Croatian J.D.O.O. (Niva Transport) — small transport / logistics supplier.", "Terminate", "LOW"),
    # 272 Doctor Anywhere Operations Pte Ltd
    ("G&A", "Doctor Anywhere (Singapore) — employee telehealth / wellness benefit.", "Terminate", "HIGH"),
    # 273 Spar Hrvatska D.O.O.
    ("Facilities", "SPAR Croatia — supermarket; office kitchen / pantry purchases.", "Optimize", "HIGH"),
    # 274 Pepe'S Italian And Liquor
    ("G&A", "Pepe's Italian & Liquor — restaurant; team event / dinner spend.", "Terminate", "HIGH"),
    # 275 Pluralsight, Llc
    ("G&A", "Pluralsight — technical e-learning subscriptions for engineering L&D.", "Optimize", "HIGH"),
    # 276 Maniax Melbourne Cbd
    ("G&A", "Maniax Melbourne — axe-throwing venue; team-building event.", "Terminate", "HIGH"),
    # 277 Dnsimple
    ("Engineering", "DNSimple — DNS hosting / domain management; overlaps with GoDaddy.", "Consolidate", "HIGH"),
    # 278 Treci Posao D.O.O.
    ("Professional Services", "Croatian D.O.O. ('Treći Posao' = Third Job) — small unidentified services supplier.", "Terminate", "LOW"),
    # 279 Gaucho Restaurants
    ("G&A", "Gaucho — UK steakhouse chain; team event / corporate dinner spend.", "Terminate", "HIGH"),
    # 280 Formswift
    ("Legal", "FormSwift — DIY legal/business document templates subscription.", "Terminate", "HIGH"),
    # 281 Safestore Ltd
    ("Facilities", "Safestore — UK self-storage; offsite storage of records / equipment.", "Optimize", "HIGH"),
    # 282 Split Tech City
    ("Marketing", "Split Tech City — Croatian tech-community / event-sponsorship organisation.", "Terminate", "MED"),
    # 283 National Securities Depository Limited(Nsdl)
    ("G&A", "NSDL — Indian central securities depository (used for ESOP / shareholding admin).", "Optimize", "HIGH"),
    # 284 Adamma Info Services Private Limited
    ("G&A", "Adamma Info Services — small Indian information / admin services supplier.", "Terminate", "LOW"),
    # 285 The Riding House Cafe
    ("G&A", "The Riding House Café — London restaurant; team-event / dinner spend.", "Terminate", "MED"),
    # 286 Stillmark Zagreb D.O.O.
    ("Professional Services", "Croatian D.O.O. (Stillmark) — small unidentified services supplier.", "Terminate", "LOW"),
    # 287 Lastpass Ireland Limited
    ("Engineering", "LastPass — password-manager subscription; overlaps with GoTo (former parent) tooling.", "Consolidate", "HIGH"),
    # 288 Taste Of Health
    ("G&A", "'Taste Of Health' — wellness / healthy-food event programme.", "Terminate", "LOW"),
    # 289 Infodata
    ("G&A", "'Infodata' — small data / information-services supplier.", "Terminate", "LOW"),
    # 290 Amazon (Aus)
    ("G&A", "Amazon Australia — ad-hoc office supplies / incidentals procurement.", "Optimize", "HIGH"),
    # 291 Regency Hampers Ltd
    ("Marketing", "Regency Hampers — UK gift-hampers supplier; corporate-gifting spend.", "Terminate", "HIGH"),
    # 292 Bella Operation A/S
    ("G&A", "Bella Center Copenhagen / Bella Sky — Danish conference venue / event spend.", "Terminate", "LOW"),
    # 293 The Plant Man
    ("Facilities", "The Plant Man — office-plant rental / maintenance service.", "Terminate", "HIGH"),
    # 294 Media Promo Plus D.O.O.
    ("Marketing", "Croatian media / promotional-services agency.", "Terminate", "MED"),
    # 295 Expert-Ing D.O.O.
    ("Professional Services", "Croatian engineering / advisory consultancy (Expert-Ing).", "Terminate", "LOW"),
    # 296 Atlassian Pty Ltd
    ("Engineering", "Atlassian — Jira / Confluence / Bitbucket licences; consolidate with Trello.", "Consolidate", "HIGH"),
    # 297 Djs For U
    ("G&A", "'DJs For U' — DJ / entertainment provider for company events.", "Terminate", "HIGH"),
    # 298 Freepik Company
    ("Marketing", "Freepik — stock images / illustrations subscription for design.", "Optimize", "HIGH"),
    # 299 Nastavni Zavod Za Javno Zdravstvo Dr. Andrija Štampar
    ("G&A", "Andrija Štampar Public Health Institute (Zagreb) — statutory occupational-health checks.", "Consolidate", "HIGH"),
    # 300 Rishi Events And Entainment
    ("G&A", "'Rishi Events And Entertainment' — Indian event organiser for company events.", "Terminate", "HIGH"),
    # 301 Kosmaz Technologies Croatia
    ("Engineering", "Kosmaz Technologies Croatia — small Croatian IT-services supplier.", "Terminate", "LOW"),
    # 302 Dhl
    ("G&A", "DHL — international parcel / shipping carrier.", "Consolidate", "HIGH"),
    # 303 Hotel Laguna D.D.
    ("G&A", "Hotel Laguna — Croatian hotel; stay / event venue spend.", "Terminate", "HIGH"),
    # 304 Bigshare Services Private Limited
    ("G&A", "Bigshare Services — Indian Registrar & Transfer Agent (shareholder / ESOP record-keeping).", "Optimize", "HIGH"),
    # 305 Zettanet
    ("G&A", "Zettanet — Australian business ISP / fibre provider.", "Consolidate", "HIGH"),
    # 306 Hahn Air
    ("G&A", "Hahn Air — IATA airline-ticketing intermediary; in T&E cluster.", "Consolidate", "HIGH"),
    # 307 Vitality Works
    ("G&A", "Vitality Works — Australian workplace-health / EAP / wellness programmes.", "Terminate", "MED"),
    # 308 Avoxi Inc
    ("SaaS", "AVOXI — cloud-telephony / global business numbers.", "Consolidate", "HIGH"),
    # 309 Zapier Inc.
    ("SaaS", "Zapier — no-code workflow automation between SaaS apps.", "Optimize", "HIGH"),
    # 310 Solarwinds, Inc
    ("Engineering", "SolarWinds — infrastructure monitoring; overlaps Papertrail (also SolarWinds) and UptimeRobot.", "Consolidate", "HIGH"),
    # 311 Xenon Savjetovanje D.O.O.
    ("Professional Services", "Croatian D.O.O. ('Xenon Savjetovanje' = Xenon Advisory) — small consultancy.", "Terminate", "LOW"),
    # 312 Floom Ltd
    ("Marketing", "Floom — UK florist marketplace; corporate-gifting / event flowers.", "Terminate", "HIGH"),
    # 313 Notino S.R.O.
    ("G&A", "Notino — Czech online cosmetics retailer; small employee-perk / gift spend.", "Terminate", "HIGH"),
    # 314 Paint&Wine, Vl. Stevo Dosen
    ("G&A", "Croatian 'Paint & Wine' sole-trader — team-building social event provider.", "Terminate", "HIGH"),
    # 315 Parcelforce Worldwide
    ("G&A", "Parcelforce Worldwide — UK parcel carrier; in shipping cluster.", "Consolidate", "HIGH"),
    # 316 Advena
    ("Professional Services", "'Advena' — small advisory / compliance supplier (function uncertain at this spend).", "Terminate", "LOW"),
    # 317 Hrvatski Nezavisnici Izvoznici Softvera
    ("G&A", "Croatian Independent Software Exporters Association — industry-body membership fee.", "Terminate", "HIGH"),
    # 318 Monile J.D.O.O.
    ("Professional Services", "Croatian J.D.O.O. (Monile) — small unidentified services supplier.", "Terminate", "LOW"),
    # 319 Puzzle Promotion J.D.O.O.
    ("Marketing", "Croatian promotional / merchandise agency (Puzzle Promotion).", "Terminate", "MED"),
    # 320 Zagrebački Holding D.O.O.
    ("Facilities", "Zagreb Holding — Zagreb municipal utility group (waste / parking / utilities).", "Optimize", "HIGH"),
    # 321 Event Ors
    ("G&A", "'Event Ors' — small event-organising supplier.", "Terminate", "MED"),
    # 322 Sportkart D.O.O.
    ("G&A", "Sportkart Croatia — go-karting / team-event venue.", "Terminate", "HIGH"),
    # 323 Interaction Design Foundation, Inc
    ("Product", "Interaction Design Foundation — online UX/design course subscription for product/design team.", "Terminate", "HIGH"),
    # 324 (Blank)
    ("Professional Services", "Unnamed / '(Blank)' payee row in source data — unidentified small expense.", "Terminate", "LOW"),
    # 325 Escape Art D.O.O.
    ("G&A", "Escape Art — Croatian escape-room venue; team-building event.", "Terminate", "HIGH"),
    # 326 Fero-Term
    ("Facilities", "Fero-Term — Croatian plumbing / HVAC / installations retailer; office maintenance.", "Terminate", "HIGH"),
    # 327 Ustanova Za Zdravstvenu Skrb P.P.
    ("G&A", "Croatian 'P.P.' health-care institution — occupational-health clinic; consolidate with other Croatian occ-health vendors.", "Consolidate", "HIGH"),
    # 328 Vistaprint
    ("Marketing", "Vistaprint — printed marketing collateral (business cards, banners).", "Consolidate", "HIGH"),
    # 329 Teb Poslovno Savjetovanje D.O.O.
    ("Professional Services", "TEB Poslovno Savjetovanje — Croatian accounting / tax advisory firm.", "Consolidate", "HIGH"),
    # 330 Illunis D.O.O.
    ("Engineering", "Croatian D.O.O. (Illunis) — small unidentified IT/tech supplier.", "Terminate", "LOW"),
    # 331 The Cook Kitchen
    ("Facilities", "'The Cook Kitchen' — corporate-catering / shared-kitchen supplier.", "Terminate", "MED"),
    # 332 Australian Taxation Office (Ato)
    ("Finance", "Australian Taxation Office — statutory tax payments / penalties.", "Optimize", "HIGH"),
    # 333 Capitol Services
    ("G&A", "Capitol Services — US registered-agent / corporate-services firm (Delaware filings).", "Consolidate", "HIGH"),
    # 334 Bonus Opinio D.O.O.
    ("Professional Services", "Croatian D.O.O. (Bonus Opinio) — small unidentified advisory supplier.", "Terminate", "LOW"),
    # 335 Dhl Express (Uk) Ltd
    ("G&A", "DHL Express UK — express parcel carrier; consolidate with global DHL.", "Consolidate", "HIGH"),
    # 336 Kat'S Kitchen D.O.O.
    ("Facilities", "Kat's Kitchen — Croatian catering / food supplier.", "Terminate", "MED"),
    # 337 Soho Kitchen Ltd
    ("G&A", "Soho Kitchen — UK restaurant / catering; team-event spend.", "Terminate", "MED"),
    # 338 Fortis Trade J.D.O.O.
    ("Facilities", "Croatian J.D.O.O. (Fortis Trade) — small office-supplies / trade supplier.", "Terminate", "LOW"),
    # 339 Till Trade D.O.O.
    ("Facilities", "Croatian D.O.O. (Till Trade) — small office-supplies / trade supplier.", "Terminate", "LOW"),
    # 340 Pret A Manger
    ("Facilities", "Pret A Manger — coffee / lunch chain; petty office / meeting spend.", "Terminate", "HIGH"),
    # 341 Axil Coffee Roasters
    ("Facilities", "Axil Coffee Roasters (Melbourne) — office coffee / café spend.", "Terminate", "HIGH"),
    # 342 Pepco Croatia D.O.O.
    ("Facilities", "Pepco Croatia — discount homeware / supplies retailer; ad-hoc office items.", "Terminate", "HIGH"),
    # 343 Lemia D.O.O.
    ("Facilities", "Croatian D.O.O. (Lemia) — small office-supplies / sundries supplier.", "Terminate", "LOW"),
    # 344 Retriever Llc
    ("Marketing", "'Retriever LLC' — small media-monitoring / marketing-data supplier.", "Terminate", "LOW"),
    # 345 Meluba Limited
    ("Professional Services", "'Meluba Limited' — small UK services supplier (function uncertain).", "Terminate", "LOW"),
    # 346 London Waste Management
    ("Facilities", "London Waste Management — office waste / recycling collection.", "Optimize", "HIGH"),
    # 347 Hilton Garden Inn - Zagreb City Hotels D.O.O.
    ("G&A", "Hilton Garden Inn Zagreb — hotel stay / event venue spend.", "Terminate", "HIGH"),
    # 348 Lider Media D.O.O.
    ("Marketing", "Lider Media — Croatian business-news publisher; ad placements / subscriptions.", "Terminate", "HIGH"),
    # 349 Uptime Robot Service Provider Ltd
    ("Engineering", "UptimeRobot — website / endpoint uptime monitoring; overlaps SolarWinds/Papertrail.", "Consolidate", "HIGH"),
    # 350 Mithras Consultants
    ("Professional Services", "Mithras Consultants — small UK consultancy; ad-hoc engagement.", "Terminate", "LOW"),
    # 351 6Sense Insights Inc
    ("Sales", "6sense — account-based marketing / intent data; overlaps Cognism and Lusha.", "Consolidate", "HIGH"),
    # 352 Ico
    ("Legal", "Information Commissioner's Office — UK data-protection registration fee (statutory).", "Optimize", "HIGH"),
    # 353 Sportska Udruga Split
    ("G&A", "Split Sports Association — community sport sponsorship / event spend.", "Terminate", "MED"),
    # 354 Prezzee
    ("G&A", "Prezzee — digital gift-cards platform; employee gifting.", "Terminate", "HIGH"),
    # 355 Inet Telecoms Ltd.
    ("G&A", "Inet Telecoms — UK business telecom / VoIP provider; in multi-telecom cluster.", "Consolidate", "HIGH"),
    # 356 Wolt Enterprises Oy
    ("Facilities", "Wolt — food-delivery for office meals / overtime catering.", "Terminate", "HIGH"),
    # 357 Platinum Office D.O.O.
    ("Facilities", "Platinum Office — Croatian office-supplies / stationery supplier.", "Terminate", "MED"),
    # 358 Snappy Snaps
    ("Marketing", "Snappy Snaps — UK photo printing / marketing-collateral printing.", "Terminate", "HIGH"),
    # 359 New Block D.O.O.
    ("Professional Services", "Croatian D.O.O. (New Block) — small unidentified supplier.", "Terminate", "LOW"),
    # 360 Cayman Islands Government
    ("Legal", "Cayman Islands Government — annual entity / registry fees for Cayman subsidiary.", "Optimize", "HIGH"),
    # 361 Officeworks
    ("Facilities", "Officeworks — Australian office-supplies retailer.", "Optimize", "HIGH"),
    # 362 Click Send Pty Ltd
    ("SaaS", "ClickSend — bulk SMS / email / fax API; low residual use.", "Terminate", "HIGH"),
    # 363 Kall Kwik Centre 565
    ("Marketing", "Kall Kwik — UK print-shop branch (collateral / business cards).", "Consolidate", "HIGH"),
    # 364 Shilton Hospitality Llp
    ("G&A", "Shilton Hospitality — Indian hospitality provider; team-event spend.", "Terminate", "MED"),
    # 365 Axosoft Gitkraken
    ("Engineering", "GitKraken (Axosoft) — git GUI client subscription; overlaps free Git tooling.", "Terminate", "HIGH"),
    # 366 Istra Wine
    ("G&A", "Istra Wine — Istrian wine merchant; corporate gifting / event spend.", "Terminate", "HIGH"),
    # 367 Gophr
    ("G&A", "Gophr — UK same-day courier / delivery API.", "Terminate", "HIGH"),
    # 368 Pan-Pek D.O.O.
    ("Facilities", "Pan-Pek — Croatian bakery chain; office breakfast / pantry spend.", "Terminate", "HIGH"),
    # 369 Uber *Eats
    ("Facilities", "Uber Eats — office meal-delivery; in catering / food-delivery cluster.", "Terminate", "HIGH"),
    # 370 Fedex Express Uk Transportation Ltd
    ("G&A", "FedEx UK — express parcel carrier; consolidate with DHL/Parcelforce.", "Consolidate", "HIGH"),
    # 371 Garden City D.O.O.
    ("G&A", "Croatian D.O.O. (Garden City) — small unidentified events / venue supplier.", "Terminate", "LOW"),
    # 372 Livingstone
    ("Professional Services", "Livingstone — software-asset-management (SAM) / vendor-licensing consultancy.", "Terminate", "LOW"),
    # 373 Ekupi D.O.O.
    ("Facilities", "eKupi — Croatian online retailer; ad-hoc office incidentals.", "Terminate", "HIGH"),
    # 374 Farmacia - Specijalizirana Prodavaonica D.O.O.
    ("G&A", "Croatian specialty pharmacy — small first-aid / health-supplies spend.", "Terminate", "HIGH"),
    # 375 Cupcake Central (Life Is Sweet Bakery)
    ("G&A", "Cupcake Central (Melbourne) — team-event / celebration spend.", "Terminate", "HIGH"),
    # 376 Post Office Ltd
    ("G&A", "UK Post Office — postage / mail services.", "Consolidate", "HIGH"),
    # 377 Currys Pc World
    ("Engineering", "Currys PC World — UK consumer electronics retailer; ad-hoc IT-hardware purchases.", "Terminate", "HIGH"),
    # 378 Brodomerkur D.D.
    ("Facilities", "Brodomerkur — Croatian construction / hardware materials retailer (office maintenance).", "Terminate", "HIGH"),
    # 379 Sport Vision D.O.O.
    ("G&A", "Sport Vision — Croatian sportswear retailer; small employee-event / team-kit spend.", "Terminate", "HIGH"),
    # 380 Harissa D.O.O.
    ("G&A", "Croatian restaurant Harissa — team dinner / event spend.", "Terminate", "MED"),
    # 381 Specijalisticka Ordinacija Medicine Rada I Sporta Ina Kardos
    ("G&A", "Croatian Dr. Ina Kardos occupational-/sports-medicine clinic — pre-employment / annual checks.", "Consolidate", "HIGH"),
    # 382 Specijalisticka Ordinacija Medicine Rada Helena Blazic
    ("G&A", "Croatian Dr. Helena Blažić occupational-medicine clinic — pre-employment / annual checks.", "Consolidate", "HIGH"),
    # 383 Ustanova Za Medicinu Rada I Sporta Dr. Novacki
    ("G&A", "Croatian Dr. Novački occupational- / sports-medicine institution — statutory worker health checks.", "Consolidate", "HIGH"),
    # 384 M&S Simply Food
    ("Facilities", "Marks & Spencer Simply Food — office groceries / snacks.", "Terminate", "HIGH"),
    # 385 Bakemono Bakers Melbourne
    ("G&A", "Bakemono Bakers (Melbourne) — small team-event / celebration spend.", "Terminate", "HIGH"),
    # 386 Coles
    ("Facilities", "Coles — Australian supermarket; office pantry / incidentals.", "Terminate", "HIGH"),
]


def main() -> int:
    with INPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)

    if len(rows) != len(ENRICHMENT):
        print(f"ERROR: input has {len(rows)} rows, enrichment has {len(ENRICHMENT)}.")
        return 1

    enriched: list[list[str]] = []
    for i, row in enumerate(rows):
        # input columns: Vendor Name, Department, Cost, Description, Suggestions
        vendor = row[0]
        cost = row[2]  # preserve as string to keep exact precision
        dept, desc, sug, conf = ENRICHMENT[i]
        assert dept in ALLOWED_DEPARTMENTS, f"bad dept {dept!r} at row {i+1}"
        assert sug in ALLOWED_SUGGESTIONS, f"bad sug {sug!r} at row {i+1}"
        assert conf in ALLOWED_CONFIDENCE, f"bad conf {conf!r} at row {i+1}"
        recurring = "N" if vendor in NON_RECURRING_VENDORS else "Y"
        enriched.append([vendor, dept, cost, desc, sug, conf, recurring])

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Vendor Name", "Department", "Last 12 months Cost (USD)",
            "Description", "Suggestion", "Confidence", "Recurring",
        ])
        writer.writerows(enriched)

    # ---- Stats ----
    print(f"(a) Row count: {len(enriched)}")

    spend_by_dept: dict[str, float] = defaultdict(float)
    for r in enriched:
        try:
            spend_by_dept[r[1]] += float(r[2])
        except (TypeError, ValueError):
            pass
    total = sum(spend_by_dept.values())
    print("\n(b) Spend by department:")
    print(f"    {'Department':<24s} {'USD':>16s}   {'%':>6s}")
    for dept, amt in sorted(spend_by_dept.items(), key=lambda kv: -kv[1]):
        pct = (amt / total * 100) if total else 0.0
        print(f"    {dept:<24s} ${amt:>14,.2f}   {pct:>5.1f}%")
    print(f"    {'TOTAL':<24s} ${total:>14,.2f}   100.0%")

    sug_count = Counter(r[4] for r in enriched)
    sug_spend: dict[str, float] = defaultdict(float)
    for r in enriched:
        try:
            sug_spend[r[4]] += float(r[2])
        except (TypeError, ValueError):
            pass
    print("\n(c) Count by suggestion:")
    print(f"    {'Suggestion':<12s} {'Count':>6s}   {'USD':>16s}   {'%spend':>7s}")
    for sug in ("Terminate", "Consolidate", "Optimize"):
        cnt = sug_count.get(sug, 0)
        amt = sug_spend.get(sug, 0.0)
        pct = (amt / total * 100) if total else 0.0
        print(f"    {sug:<12s} {cnt:>6d}   ${amt:>14,.2f}   {pct:>6.1f}%")

    print("\n(d) Non-recurring (Recurring=N) spend — exclude from savings math:")
    nr_rows = [r for r in enriched if r[6] == "N"]
    nr_total = 0.0
    for r in nr_rows:
        try:
            nr_total += float(r[2])
        except (TypeError, ValueError):
            pass
    print(f"    {'Vendor':<40s} {'Dept':<22s} {'USD':>14s}")
    for r in nr_rows:
        try:
            cost_f = float(r[2])
        except (TypeError, ValueError):
            cost_f = 0.0
        print(f"    {r[0][:40]:<40s} {r[1]:<22s} ${cost_f:>12,.2f}")
    pct_nr = (nr_total / total * 100) if total else 0.0
    print(f"    {'TOTAL Recurring=N':<40s} {'':<22s} ${nr_total:>12,.2f}   ({pct_nr:.1f}% of all spend)")
    print(f"    Recurring=Y spend baseline: ${total - nr_total:,.2f}")

    print("\n(e) LOW-confidence rows:")
    lows = [r for r in enriched if r[5] == "LOW"]
    print(f"    ({len(lows)} rows — please QA)")
    print(f"    {'Vendor':<60s} {'Dept':<22s} {'USD':>14s}  Suggestion")
    for r in lows:
        try:
            cost_f = float(r[2])
        except (TypeError, ValueError):
            cost_f = 0.0
        print(f"    {r[0][:60]:<60s} {r[1]:<22s} ${cost_f:>12,.2f}  {r[4]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
