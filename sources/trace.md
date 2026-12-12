# Follow an invitation to its amendments

Run the three archived examples from the repository root.

```sh
./tenderctl sources discover --trace
python3 -B -m unittest discover -s sources/tests -p 'test_trace.py'
```

Open `evidence/sources-discover/trace.json`. The same check runs under `phase_check` in P004.26. It reads the public [sample](../data/sample.json) and [citation index](data/traces.json) offline. The first evidence in each chain is the original invitation identified on the issuer’s listing. The precise time of its first online appearance is unknown. All submission times below are historical and in IST.

| Issuer listing | Original bidding instructions | Selected changes to submission |
| --- | --- | --- |
| [BSBCCL](https://bsbccl.bihar.gov.in/new_v/NewTenderDetails.aspx?TenderD=NewTenderDetails.aspx) · NIT-04/2026-27 | [30 April 2026 NIT, p. 1](https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/04052026130035.pdf#page=1), rows 01 and 02 and item 4, sets 10 June at 15:00 for both works. [Page 2](https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/04052026130035.pdf#page=2), clauses 13–21, covers use of Bihar eProc2 and payment. | A [separate issuer register](https://bsbccl.bihar.gov.in/new_v/NewCorrigendumInfo.aspx?Cor=NewCorrigendumInfo.aspx) led to the [26 May](https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/27052026120705.pdf#page=1) and [13 June](https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/13062026115809.pdf#page=1) corrections. Page 1, item 1 in each moved Group 02 to 15 June, then 22 June, at 15:00. Group 01 retained 10 June. |
| [NLSIU academic block](https://www.nls.ac.in/news-events/request-for-proposals-reconstruction-of-new-academic-block-at-nlsiu/) | The [28 February 2025 RFP, p. 2](https://www.nls.ac.in/wp-content/uploads/2025/02/RFP-Redevelopment-of-New-Academic-Block.pdf#page=2) required separate sealed technical and commercial bids. Schedule row 3 set 21 March at 17:00. | On the same page, [Addendum 2, p. 1](https://www.nls.ac.in/wp-content/uploads/2025/03/Addendum-2-Extension-of-Timelines-of-Tender-for-NAB-Reconstruction-1.pdf#page=1), entries 1 and 2, moved both deadlines to 28 March at 17:00. The linked revised pricing archive has no confirmed publication date. |
| [NLSIU library walkway](https://www.nls.ac.in/news-events/call-for-quotations-construction-of-entry-walk-way-for-library-area-at-the-nlsiu/) | The [25 January 2023 RFQ, p. 1](https://www.nls.ac.in/wp-content/uploads/2023/01/entry-walkway.pdf#page=1), clauses 1 and 4 and timetable, identified Annexure 1 and set 4 February at 17:00. | The listing linked the [3 February correction, p. 1](https://www.nls.ac.in/wp-content/uploads/2023/01/corrigendum-walkway.pdf#page=1). It replaced the pricing annexure and extended quotations to 9 February at 17:00. |

## Reading the report

- Each `traces` entry has three steps. The notice and amendment roles can share a page. The submission step cites the issuer’s instructions. The Bihar NIT names eProc2, but the archive contains no verified transaction link or portal pack for this invitation.
- `lots` gives the original page and submission history endpoints. `citations` preserves the exact public links including PDF page numbers and issuer query strings. Graph URLs use the static paths only. In the index, each key is a sample invitation ID. `issuedOn` gives the document date, while `*ObservedAt` fields record the archive check in UTC to whole seconds. Each `changes` entry identifies one lot, its earlier and revised submission times, and the dated correction.
- `without_amendment` shows what happens when only the Bihar amendment channel is removed. Its notice and bidding instructions survive. Both corrections lose their discovery path and appear in `lost_citations`. Both university traces must still pass unchanged.
- `input_sha256` covers the three sample records in catalogue order and the citation index, encoded as a JSON pair with sorted keys. `replay` checks a fresh graph evaluation of that input.

A complete trace means that all three roles are supported for this example. The examples cannot establish current bidding status, publisher-wide coverage or the absence of later changes.
