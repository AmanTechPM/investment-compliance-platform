# Regulatory sources

The rules below are **paraphrased and simplified** for a synthetic platform. They show how each regime is modelled,
not everything a firm must do. Check the primary sources and take legal advice. **Not legal advice.** Last reviewed
December 2026.

## United States: beneficial ownership (Schedules 13D and 13G)

What the platform models:

- Qualified institutional investors (Schedule 13G): an initial filing within 45 days after the end of a calendar
  quarter at which ownership is above 5%, or within five business days after the end of a month at which it is above
  10%, whichever is earlier. Amendments five business days after a month-end above 10% and after later changes of
  more than 5%; within 45 days after a quarter-end for other material changes, including falling to 5% or below.
- Schedule 13D (control intent): within five business days of exceeding 5%; amendments within two business days of a
  material change, with acquisitions or dispositions of 1% or more treated as material.
- Business days are SEC business days (federal holidays excluded, so Columbus Day counts as a holiday even though the
  exchanges open). Schedules 13D and 13G filed by 10 p.m. Eastern time receive that day's filing date.
- Beneficial ownership counts shares plus rights to acquire within 60 days (here: ADRs by ratio, and options and
  convertibles flagged as exercisable within 60 days).

Simplified or left out: group formation, voting and investment power analysis, cash-settled derivatives, exempt
investors and passive investors, Schedule content and the structured-data requirements.

Sources: SEC, [Modernization of Beneficial Ownership Reporting, Release 33-11253, fact sheet](https://www.sec.gov/files/33-11253-fact-sheet.pdf);
[17 CFR 240.13d-1](https://www.ecfr.gov/current/title-17/section-240.13d-1) and
[240.13d-2](https://www.ecfr.gov/current/title-17/section-240.13d-2).

Not modelled: short-position reporting on Form SHO under Rule 13f-2, whose compliance date the SEC has extended to
2 January 2028 (SEC order of 3 December 2025 granting temporary exemptive relief;
[Federal Register public inspection copy](https://public-inspection.federalregister.gov/2025-22158.pdf)). The change
radar tracks it as an open item with no control yet.

## European Union: short selling

- Net short positions in shares are notified to the competent authority from 0.1% of issued share capital and at each
  0.1% step above, in both directions, and published from 0.5%.
- Notification by 15:30 on the following trading day; the position is calculated at midnight at the end of the
  trading day.

Sources: [Regulation (EU) No 236/2012](https://eur-lex.europa.eu/eli/reg/2012/236/oj), Articles 5, 6 and 9
([Article 9 in ESMA's interactive single rulebook](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/ssr/article-9-method-notification-and-disclosure));
[Commission Delegated Regulation (EU) 2022/27](https://eur-lex.europa.eu/eli/reg_del/2022/27/oj/eng) (the 0.1%
threshold).

## United Kingdom: short selling

- Notification to the FCA from 0.2% of issued share capital and at each 0.1% step.
- Until 12 July 2026 (onshored EU regime): notification by 15:30 on the next trading day, and individual public
  disclosure from 0.5%.
- From 13 July 2026 (Short Selling Regulations 2025 and the FCA's Short Selling Sourcebook): notification by 23:59
  on T+1, and the FCA publishes aggregated net short positions by company without identifying holders.

Sources: FCA, [PS26/5: Changes to the UK Short Selling Regime](https://www.fca.org.uk/publications/policy-statements/ps26-5-changes-uk-short-selling-regime);
[FCA short selling pages](https://www.fca.org.uk/markets/short-selling).

## India: takeover code disclosures and the foreign portfolio investor limit

- SEBI (Substantial Acquisition of Shares and Takeovers) Regulations, 2011, Regulation 29: disclosure on reaching 5%
  (with persons acting in concert), then on each change of more than 2% since the last disclosure, including a fall
  below 5%, within two working days.
- A foreign portfolio investor with its investor group must hold less than 10% of a company's total paid-up equity on
  a fully diluted basis. An investor in breach may divest, or reclassify the holding as foreign direct investment
  under the operational framework, within five trading days of the settlement of the trades that caused the breach.
  The platform models settlement as T+1.

Sources: [SEBI formats under the SAST Regulations](https://www.sebi.gov.in/filings/takeovers/nov-2011/formats-for-reports-disclosures-as-per-sebi-sast-regulations-2011_21699.html);
RBI, [operational framework for reclassification of foreign portfolio investment to FDI](https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=12749);
SEBI circular SEBI/HO/AFD/AFD-POD-3/P/CIR/2024/152 (11 November 2024).

## United States: futures position limits

- Limits apply to the spot month, any single month and all months combined; positions in accounts a person controls
  are aggregated.
- Accounts carried by an independent account controller are exempt from aggregation, except for the spot month in
  physical-delivery contracts.
- For physical-delivery contracts the spot month begins at the close of business on the trading day before the first
  day delivery notices can be issued (or before the third-to-last trading day, if earlier) and ends at expiry. The
  synthetic contract takes its first notice day as the last business day before the contract month.
- Limit levels in the platform are synthetic.

Source: CFTC, [17 CFR Part 150](https://www.ecfr.gov/current/title-17/chapter-I/part-150) (150.1 definitions, 150.2
limits, 150.4 aggregation).

## Pre-trade rules referenced in the rulebook

- Locate before a short sale: SEC [Regulation SHO Rule 203(b)(1)](https://www.ecfr.gov/current/title-17/section-242.203);
  EU short selling Article 12 (covering requirements).
- UCITS concentration (the 5/10/40 pattern): [Directive 2009/65/EC](https://eur-lex.europa.eu/eli/dir/2009/65/oj),
  Article 52.
- Firm policies (restricted and grey lists, ownership below 15%, order size, fund-level limits) are synthetic and
  labelled as such in `rulebook.toml`.

## Market abuse surveillance

- EU and UK Market Abuse Regulation: firms must have effective arrangements, systems and procedures to detect and
  report suspicious orders and transactions (Article 16), and the regulation describes manipulation indicators
  (Article 12 and Annex I). [Regulation (EU) No 596/2014](https://eur-lex.europa.eu/eli/reg/2014/596/oj).
- FCA [Market Watch 79](https://www.fca.org.uk/publications/newsletters/market-watch-79) (May 2024): surveillance
  failures caused by data and alert logic, and a peer review of how firms test front-running surveillance models
  (parameter calibration, model logic, code, data completeness).
- FCA [Market Watch 86](https://www.fca.org.uk/publications/newsletters/market-watch-86) (October 2026),
  observations from visits to retail brokers that the FCA says may be relevant to other firms: testing alert
  calibration is what shows alerts fire as expected; most firms tested, but the testing was often limited; and some
  alert settings did not reflect the firm's trading activity and risks.

The surveillance harness (sweeps, below-the-line review, completeness checks, outage experiments) is a response to
these findings; it is not a statement of what any regulator requires.

## United Kingdom: transaction reporting

What the platform models:

- An investment firm that executes a transaction in a financial instrument reports complete and accurate details to
  the FCA as quickly as possible, and no later than the close of the following working day. Instruments are in scope
  when they are admitted to trading or traded on a UK, Gibraltar or EU trading venue (UK MiFIR Article 26). The
  platform treats UK and EU venues as in scope and computes the deadline as 23:59 on the next UK working day.
- When a firm finds an error or omission in its transaction reports, including a report it never sent, it cancels
  and corrects the reports and notifies the FCA. The FCA's page on transaction reporting describes the errors and
  omissions notification; the notification states when the problem first occurred and how many reports it affected.
- A report carries a subset of the fields in the UK version of the technical standards on transaction reporting
  (Delegated Regulation (EU) 2017/590). The firm acts as agent for its funds, so a fund is the buyer or seller.

The new regime: the FCA's PS26/15 (3 August 2026) replaces these rules with new rules in its Handbook from 3 April
2028. It cuts the reportable fields from 65 to 52, narrows scope to instruments tradeable on UK venues (removing
instruments traded only on EU venues, and FX derivatives), makes the FCA's own instrument reference data the golden
source for reportability, and shortens the default back-reporting period from five years to three. CP25/32
(November 2025) was the consultation. The platform does not implement the new regime yet; the change radar shows it
as open.

Sources: [UK MiFIR Article 26 on legislation.gov.uk](https://www.legislation.gov.uk/eur/2014/600/article/26);
[Delegated Regulation (EU) 2017/590 on legislation.gov.uk](https://www.legislation.gov.uk/eur/2017/590);
FCA, [Transaction reporting](https://www.fca.org.uk/markets/transaction-reporting);
FCA, [PS26/15: Improving the UK transaction reporting regime](https://www.fca.org.uk/publications/policy-statements/ps26-15-improving-uk-transaction-reporting-regime);
FCA, [CP25/32](https://www.fca.org.uk/publications/consultation-papers/cp25-32-improving-uk-transaction-reporting-regime).

LEIs follow ISO 17442 (20 characters, the last two check digits computed with ISO 7064 MOD 97-10). Every LEI in the
platform uses the synthetic prefix `ZZZZ`.

## United States: Form 13F

What the platform models:

- An institutional investment manager with investment discretion over 13(f) securities worth $100 million or more on
  the last trading day of any month of a calendar year files Form 13F. The platform checks the month-ends of the
  quarter being reported; the rule looks at the previous calendar year to decide the quarterly filings.
- Long positions only, aggregated across every account the manager has discretion over; short positions are not
  reported and are never netted against longs.
- Values at the quarter-end close, rounded to the nearest dollar on filings made from 3 January 2023 (the 2022
  amendments; before that, to the nearest thousand dollars).
- Holdings of fewer than 10,000 shares and less than $200,000 in value may be left out.
- Due within 45 days after the quarter-end, on the next business day if that falls on a weekend or holiday.

Simplified or left out: listed options and convertibles on the SEC's official list, CUSIPs (the ISIN stands in),
voting authority, confidential treatment, and other managers' reporting.

Sources: SEC, [Frequently Asked Questions About Form 13F](https://www.sec.gov/rules-regulations/staff-guidance/frequently-asked-questions-about-form-13f);
[17 CFR 240.13f-1](https://www.ecfr.gov/current/title-17/section-240.13f-1).

## Personal trading

What the platform models:

- Advisers' codes of ethics (US Advisers Act Rule 204A-1): access persons report their holdings when they become
  access persons and at least once every twelve months after that, report their transactions within 30 days after
  each quarter-end, and obtain approval before acquiring securities in an initial public offering or a limited
  offering.
- UK firms' personal account dealing rules (FCA COBS 11.7): arrangements to stop staff from personal transactions
  that would involve market abuse, the misuse of confidential information or a conflict with clients, and prompt
  notice to the firm of personal transactions.

Firm policy, synthetic: which instruments are exempt (broad index funds, government bonds) and which are prohibited
(single-stock options, CDS, futures, convertibles, short sales); the holding period (30 days, 60 days from 15 January
2027); the look-back on the firm's own trading; the 30-day desk window; the approval lasting until 23:59; the
generic refusal message; and the probing threshold.

Sources: [17 CFR 275.204A-1](https://www.ecfr.gov/current/title-17/section-275.204A-1);
FCA Handbook, [COBS 11.7](https://www.handbook.fca.org.uk/handbook/COBS/11/7.html).

## Further items on the change radar

The radar's corpus also summarises these publications. The platform does not model them beyond triage.

- Form SHO (Rule 13f-2): adopted 13 October 2023; effective 2 January 2024 with compliance from 2 January 2025; a
  February 2025 exemption moved compliance to 2 January 2026, and a December 2025 order moved it to 2 January 2028,
  with first filings due 14 February 2028. SEC press releases
  [2023-221](https://www.sec.gov/news/press-release/2023-221) and
  [2025-37](https://www.sec.gov/newsroom/press-releases/2025-37);
  [Federal Register, 2025-22158](https://public-inspection.federalregister.gov/2025-22158.pdf).
- T+1 settlement: compliance in the US from 28 May 2024 (SEC press release
  [2023-29](https://www.sec.gov/news/press-release/2023-29)); the UK from 11 October 2027 under a draft statutory
  instrument published on 20 November 2025 ([HM Treasury](https://www.gov.uk/government/publications/accelerated-settlement-t1)),
  the same day as the EU.
- US Treasury clearing: compliance dates extended to 31 December 2026 for cash transactions and 30 June 2027 for
  repo ([Federal Register, 2025-03351](https://public-inspection.federalregister.gov/2025-03351.pdf)). The
  synthetic firm trades neither, so the item does not apply.
- EU Digital Operational Resilience Act: applies from 17 January 2025
  ([Regulation (EU) 2022/2554](https://eur-lex.europa.eu/eli/reg/2022/2554/oj)); routed to technology risk.

