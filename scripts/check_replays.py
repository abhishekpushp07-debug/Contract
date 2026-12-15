"""Replay the public regression cases once. This does not grant sign-off."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

if __package__:
    from .suites import ordered
else:
    from suites import ordered


ROOT = Path(__file__).resolve().parents[1]

# Phase, tenderctl command, paired pocket, original cases, compare_runs.py digest.
GROUPS = (
    ("C001", "coverage evaluate", 10, 26,
     "0c2c494978725ac53668539f58b2e45f06b9237d82d1d27d61e55a49aae9b5e1"),
    ("C002", "geo resolve", 9, 26,
     "3972a0d8845cbfd5c7d09c8a89ebedf458f2910da71525a14f6adcba19027c31"),
    ("C003", "buyers lookup", 21, 26,
     "5711a8f7f8916c8d75172d2a9c48abc36351cb8710f9e0e8d8f4569c1d8c7dd6"),
    ("C004", "sources discover", 17, 26,
     "d08260424ebf4628274a19734f3b350b4f0602351b3c55edab981ed223c6cdf9"),
    ("C005", "rights evaluate", 19, 26,
     "7a6579a03233658b8cce08cdf11a429b27ff7964773a8322db1c757e75191080"),
    ("C006", "sources onboard", 12, 26,
     "80dfa072319c99bcc16e4b0be493cdcf9b4b3bb388f85b6a1cabd50b37f9970b"),
    ("C007", "audit baseline", 3, 26,
     "0095d419ef897bc476697c6afc0f953495f1fbe4b26ea22fa1065303ecd27dca"),
    ("C008", "rollout rank", 1, 26,
     "606dd66ab8642075f4358b71ba9e1f2d5d523147131ff6df3d34ccbb97143557"),
    ("C009", "ops triage", 11, 26,
     "fe14c5b84c7a58fe5d891243439843e4af91a3eb6df14b71f8feb6fed0cedac1"),
    ("C010", "coverage publish", 1, 26,
     "643b3c1918764c8be5c48819cbc20c7526a277be4db2e4de05dcf6c54e26cdc8"),
    ("C011", "frontier claim", 11, 26,
     "783af4ed9dd728532efa1ed0587381b40a91990b5d353eff003d446655a748b0"),
    ("C012", "schedule simulate", 15, 26,
     "cc821f462552b0a1718157112f3a577edc36a1b3fffc782cb0ea02797a7c4ea5"),
    ("C013", "budget admit", 10, 26,
     "6a0a4bcb5655e77ed14e8886ced74f5a6ddc5f091c618677984e0c34e3da1135"),
    ("C014", "network decide", 24, 26,
     "8a764929c95d314a89f6b228aa43bf7c4df013c72cff2d5f060b61c2eb882717"),
    ("C015", "http revalidate", 1, 26,
     "0441055c4aef6e30d6f27629ae72bff2f3cc992132f94c16e693cf74b9b28a97"),
    ("C016", "retry simulate", 5, 26,
     "73de6f3e89f8a16df6bb789391e7f082bdeabfaccca08f4de0073e6dac0d1f96"),
    ("C017", "render inspect", 10, 26,
     "f9528ed94ec4498ec3c4d7b618f66fcffb4a5a1ca8040afaf4b9e571abcae7ee"),
    ("C018", "history import", 9, 26,
     "b91700cc2534402c76c8ec9d9df09b5cf795152426516ad3f9771da3352766f2"),
    ("C019", "evidence explain", 17, 26,
     "b519573bc8a307c47da0e7256442e003e523aaef4417c881a46667f478886fed"),
    ("C020", "migration reconcile", 4, 26,
     "6744449f71608adda394b38ca8b8c0a513632f61bd982c2a302a9da9b2e614d9"),
    ("C021", "adapter replay", 19, 26,
     "82172a4d74f7a5d66b2834e64bfdb1286ffd1bb7ab05c645567ce92d06ff7e72"),
    ("C022", "nic inspect", 9, 26,
     "3006c94d0bc7f2c3870829946a915e155e7dcf0dcef745c3de5a99d718bb6b33"),
    ("C023", "gem inspect", 4, 26,
     "5f4b626fd3d4e7ae2406c5b89131c0f06989d49b16df0fe4e19912a41687312c"),
    ("C024", "state inspect", 1, 26,
     "184721d39fba61da3760ed9d61a18ef6aef6e4d25e14da8e3fdc5328375f9009"),
    ("C025", "sector inspect", 2, 26,
     "dec3d86d89cee7274c67831b6c442689354bb842f2a36d28743b19ae59a89be1"),
    ("C026", "district inspect", 6, 26,
     "ee39209ad3efaf8a2b42d39d70ab2e8877037e1895bb9c1099bd5a6cdfef4a6a"),
    ("C027", "feeds import", 5, 26,
     "f8e7c3c7e634c266b50c00c8cd21e49e1047f90f0412c060f66b35077d0bbe02"),
    ("C028", "pages reconcile", 5, 26,
     "afb62ff978e984a0e861dd7136f4eb0b1c6906497e64c1a2a7f5925e2bdfd806"),
    ("C029", "detail inspect", 8, 26,
     "a2eef427a3f91dc222afd609658f043b3342a76994e4a17177193999c16e9d6d"),
    ("C030", "drift diagnose", 22, 26,
     "cb4ec79270828cc953dcd414dd2037358281f7359769b5b748c8032e99937256"),
    ("C031", "identity resolve", 5, 26,
     "8c9de0daaa6511b0ea2db36cf7cc2f90c5f8f13dddb1d33414395d7ad29dddbd"),
    ("C032", "dedup adjudicate", 19, 26,
     "3beee6ed1978011c881063838d0d2fd768eb4648b5ce9b3b48cd9c147c706aa0"),
    ("C033", "lots inspect", 14, 26,
     "a3dde27990d24e2fcb34c7efd402b476bb6f2cfeba673a0ef3dd4dc261c018a0"),
    ("C034", "lifecycle replay", 11, 26,
     "e7c71fbf6b86633aab87361f9dbf250c58cf6fd7d0f333a5950e22b0306a5d56"),
    ("C035", "amendment apply", 16, 26,
     "4565926ddde61203cbb279f94df02dd353d09e01d73d5ee96b5dfef5f43ba51d"),
    ("C036", "rounds trace", 9, 26,
     "a45494a16298281a8d705552f1fd16a6f2b7a3a476618e0464fb0a1e55ded414"),
    ("C037", "conflicts resolve", 14, 26,
     "bc850dadeebd947cf7ce5949d4b93944ccffdd7e95ff71f0b399155cdc58787f"),
    ("C038", "normalize field", 2, 26,
     "5bc4e3aee4e5203c46bfb7a8243999180f99c18913a38f7f4662c6181fecea9e"),
    ("C039", "worksites resolve", 13, 26,
     "835c348634baf65f313a68746bbcd8f189ac40ad3f1b8aa56d121da3b3a12e7f"),
    ("C040", "revisions publish", 5, 26,
     "aee3950705e8e623695402cd61a7464cb532c84231db39d77a34f9ccaf2f0fc7"),
    ("C041", "manifest discover", 24, 26,
     "9df95b0989660510ab42a75fd87d292a568c308c2e74a9c42e799730fb55dd8b"),
    ("C042", "documents classify", 15, 26,
     "beed546c83c4a94892d82e364b35bbfbf45dba5165b5d8e2a42d10f611a609fc"),
    ("C043", "locators resolve", 2, 26,
     "ae00dc2a326de6148f5d76180ace20806164d373ac0a6dfbc7ca5c79ff7d745e"),
    ("C044", "transfers verify", 11, 26,
     "70d07fcf810b06f59002b0b9eb615534593a6ec06f69ed0edeb9102d116addca"),
    ("C045", "objects reconcile", 1, 26,
     "47b29de3b17f785ed761483f5c1524bd81f64d08461bac721dc3a2139939d966"),
    ("C046", "inspect document", 10, 26,
     "23438f3d6bb7bf357fbd50395ee1c5df8f5f2ca1e0aceec7d1a915a45b47ed13"),
    ("C047", "versions choose", 3, 26,
     "59b746cef4f1843746704414b29114a6d8bdac0c0c57f33ea47c098b7f1b3f8b"),
    ("C048", "availability diagnose", 16, 26,
     "5e890b1dfd3b2eddd13b45768d538d2ee9fb9f63b4c518754daec8a1c0c16ffe"),
    ("C049", "packs build", 14, 26,
     "03b5520b80e0aad8334f1625c446afe2dfaba6d8ce5013228287fb2c4c82a5f8"),
    ("C050", "attachments audit", 11, 26,
     "0a7aad8a80561f77475961fea9275f3ac5658e737fccf2e31944ad34adaf20a0"),
    ("C051", "ingestion classify", 17, 26,
     "cad3d0a0564f169fc25da0481867ea4cddb88f8982caf55879a176940dd3f334"),
    ("C052", "pdftext extract-page", 2, 26,
     "eadab1f30b145c8a57b3610e55d6b222d568618214ae991905641b19b75fec7e"),
    ("C053", "ocr recognise", 6, 26,
     "ca26fc82c1dd3acfd7fe59e6e3050e3bb9cc02bf230a1ef7262235b3e48aa226"),
    ("C054", "tables build-table", 5, 26,
     "2edd40254b172d75b34a07a8b1c218971d4a3d112f18c89cb102055420ad7c5f"),
    ("C055", "workbook inspect-sheets", 7, 26,
     "4b14f4e6f3f7fa4c6f71a708ee407ef390f6c0cc187ed00aac795254997740f1"),
    ("C056", "boq read-items", 6, 26,
     "10d57238a5157a9189c2602a6ef78ca3d921c216db46a2a8e1736b0ae2a9917f"),
    ("C057", "clauses extract-sections", 9, 26,
     "42de888387bcaeab6822ba6152844b61572fb78cd8cf8e5115533e5f1a1209d2"),
    ("C058", "values normalize", 19, 26,
     "af3314174858056a3be3b71a34213dd9e0d67b1ba487be52f7ee82f6cba6d28e"),
    ("C059", "drawings inspect-members", 2, 26,
     "a8a7916d6cff15ad3d7d41f94ce0df687569b73bdcf54cd4ce8f17ff347e5740"),
    ("C060", "extraction evaluate", 24, 26,
     "8ef6115241318b2896182ff0b523af2e7235339cc8e2d0357a471e73c0a50143"),
    ("C061", "amendments discover-amendments", 10, 26,
     "4616c9bc9944c367267f40a88b4b79df20f937559b9ec35641e78da2224c93e2"),
    ("C062", "linking resolve-parent", 23, 26,
     "085fcee781607b5d31d0546b727f063dda3da3bf0fc8059c14cea1dd205c3c5c"),
    ("C063", "milestones apply-schedule-change", 5, 26,
     "38cd0db8d0d750aca70e60584e0147976c4b3402fb788593363374f82a304b6a"),
    ("C064", "diffing compare", 3, 26,
     "f252e1c7a38510dd97ae61b18db20017596e9c1144ea8e4e06ba2482aa52ef0b"),
    ("C065", "cancellations apply-cancellation", 7, 26,
     "69b309361a210608b84c0a812b86922fef367f2c8e1a7f141452a67f67553f19"),
    ("C066", "retenders link-successor", 21, 26,
     "c007b86ee53281a90f59d10c1aedba2851386513a5f7f056614d129934803016"),
    ("C067", "clarifications parse-minutes", 6, 26,
     "c860d0436f6f74c8d457eefa7be6c7a80a91c862ad72eb5de6970043d7295d83"),
    ("C068", "awards classify-outcome", 3, 26,
     "615ef77d4e982797b3c8c5a80c425372e4ab52be0f6d4fe08d04cabc643739ec"),
    ("C069", "timeline project", 3, 26,
     "34e0267a005fa0569b2accddd470582df41aff963906ada3041714dcd4996613"),
    ("C070", "auditflow replay", 14, 26,
     "6556bfeb2f36c0c06673ee41719acb94a4474a5d2af12b75d589c6f98711b75c"),
    ("C071", "gazetteer apply-reference-release", 8, 26,
     "268151152257450057116915e428114f62b4ac119b504e672fdcb8585f9e658c"),
    ("C072", "geocoder assign-locations", 1, 26,
     "a5802e7dd326071c4c15072b87bc0e6c8546c078de6390d18d6c5ceb54c3a309"),
    ("C073", "taxonomy classify-work", 12, 26,
     "b3085cb5a13e88f3ef29c98aad70579b28abcca8a232f7e0c3478f9d378a8b78"),
    ("C074", "indexing index-projection", 15, 26,
     "34973a8fd1820e68f445474f9a353024001bf041475d8c5930581fc59af6c3ed"),
    ("C075", "search query", 18, 26,
     "613dec9694e7dab9219e991ca9c2bbfcd87e4eaae48241d87829950d359e48f2"),
    ("C081", "scheduler claim-next", 9, 26,
     "ff64a6b9d275e245756819e335653ab124b3a19a0ec6416db7ae999db396053e"),
    ("C082", "schemas apply-revision", 16, 26,
     "c595a3286a0d398699cdd95c3420ce4cc3ebadae7b681f4e7aa6e596f1c90dd5"),
    ("C083", "blobs commit-stream", 7, 26,
     "30031b5dcf2f8736eb7e0885d05a2b735286a93f04101cdfb12837a9a48fa22f"),
    ("C084", "telemetry observe-source-run", 3, 26,
     "447e9a5332255a181cdebc9e8bdf38fc86feb534789bca9b0e3f0347429bd02b"),
    ("C091", "registry publish-scope", 9, 26,
     "64effe5a936f51746d7d341880d038f54534372e9aa3b7052bb55e07d28a9d50"),
    ("C076", "cards render-card", 7, 26,
     "316d88713042de4f9ff554d563cfce6f48f2dec22d9a9c52c79e1102bbe64581"),  # L10.17: "No file attached"
    ("C088", "incidents handle", 7, 26,
     "8ee269ce9a4fe8432a52bd1a12676c904ccd9b74695cfa262d13ec8b733888cc"),
    ("C092", "sampling draw", 18, 26,
     "4ffe0c1d9cf8affdcc9243209dcc0422d9c82e2c91046db68674c8b27bde0421"),
    ("C077", "notices render-detail", 7, 26,
     "a5e41fac770d83cfb6382fe56e37066f0ad6a9922ea70de95ccd1d94a609bffd"),
    ("C078", "watches evaluate", 6, 26,
     "6c7c41cf3b764257945b51c14397710d74d9059d739e07af0086bf926df9f08b"),
    ("C093", "recall score-matches", 8, 26,
     "478f2b36e3c7c36baa60ff594311f0140b767d3966b5642981af9d5ad10a38ce"),
    ("C094", "completeness compare-manifest", 1, 26,
     "b312b225d968deb041884a58ce8e03e30d11d617fe525a997cd81b4e62e081cb"),
    ("C079", "dispatch deliver", 11, 26,
     "7e077fecb0ea26d5c000758a150f5592e2db1d074195dade049172ed6e0d31cb"),
    ("C087", "access authorize", 16, 26,
     "f242280581ed1aad5319805c0ea35e7c36e7b72c7dd316a8cb285ae0ce2f721b"),
    ("C095", "freshness measure", 7, 26,
     "1a43b76b2c6b52bfaf35c647def0ae1d7dcb399f492aea7b317a9a311bc1667b"),
    ("C086", "recovery restore", 4, 26,
     "85014d431036f16e59e872e06c59d9ea80bacc96f8ada0ed00b6d58f774215f7"),
    ("C089", "trail reconstruct", 5, 26,
     "d15be5f1773ca70de36d7476f026d4b604332469bd15299e248f58a5d3874a46"),
)


def verify(root, phase, paired, count, baseline):
    digest = sha256()
    for n in range(1, count + 1):
        case = f"P{phase[1:]}.{n:02}"
        pocket = f"{phase}.{n - (n > paired):02}"
        folder = root / case
        files = list(folder.glob("*.json"))
        if (folder.is_symlink() or len(files) != 1 or files[0].is_symlink()
                or not files[0].is_file()):
            raise ValueError(f"{case} requires one regular JSON decision")
        payload = files[0].read_bytes()
        record = json.loads(payload)
        if not isinstance(record, dict) or record.get("case") != case or record.get("pocket") != pocket:
            raise ValueError(f"{case} mapping mismatch, expected {pocket}")
        if record.get("result") != "pass" or record.get("replay") != "pass":
            raise ValueError(f"{case} missing passing replay")
        mutation = record.get("mutation_detected")
        if not isinstance(mutation, str) or not mutation.strip():
            raise ValueError(f"{case} missing negative control")
        if not all(record.get(key) for key in ("fixture", "expected", "decision")):
            raise ValueError(f"{case} incomplete decision")
        fixture = json.dumps(record["fixture"], sort_keys=True, ensure_ascii=False, allow_nan=False)
        if sha256(fixture.encode()).hexdigest() != record.get("input_sha256"):
            raise ValueError(f"{case} input digest mismatch")
        if phase == "C008":
            csv = folder / "source-priority.csv"
            if (csv.is_symlink() or not csv.is_file()
                    or sha256(csv.read_bytes()).hexdigest() != record.get("csv_sha256")):
                raise ValueError(f"{case} priority CSV missing or changed")
        if phase == "C012":
            trace = folder / "cadence-trace.jsonl"
            if (trace.is_symlink() or not trace.is_file() or files[0].name != "cadence-decision.json"
                    or len(list(folder.iterdir())) != 2
                    or sha256(trace.read_bytes()).hexdigest() != record.get("trace_sha256")):
                raise ValueError(f"{case} cadence trace missing or changed")
        if phase == "C013":
            ledger = folder / "dispatch-ledger.jsonl"
            if (ledger.is_symlink() or not ledger.is_file() or files[0].name != "budget-decision.json"
                    or len(list(folder.iterdir())) != 2
                    or sha256(ledger.read_bytes()).hexdigest() != record.get("ledger_sha256")):
                raise ValueError(f"{case} dispatch ledger missing or changed")
        if phase == "C016":
            trace = folder / "recovery-schedule.jsonl"
            if (trace.is_symlink() or not trace.is_file() or len(list(folder.iterdir())) != 2
                    or sha256(trace.read_bytes()).hexdigest() != record.get("trace_sha256")):
                raise ValueError(f"{case} missing or altered recovery-schedule.jsonl")
        if phase == "C020":
            trace = folder / "migration-comparison.csv"
            if (trace.is_symlink() or not trace.is_file() or len(list(folder.iterdir())) != 2
                    or sha256(trace.read_bytes()).hexdigest() != record.get("csv_sha256")):
                raise ValueError(f"{case} missing or altered migration-comparison.csv")
        if phase == "C050":
            trace = folder / "attachment-audit.csv"
            if (trace.is_symlink() or not trace.is_file() or len(list(folder.iterdir())) != 2
                    or sha256(trace.read_bytes()).hexdigest() != record.get("csv_sha256")):
                raise ValueError(f"{case} missing or altered attachment-audit.csv")
        digest.update(case.encode())
        digest.update(sha256(payload).digest())
    if len(list(root.iterdir())) != count:
        raise ValueError(f"{phase} unexpected output")
    if digest.hexdigest() != baseline:
        raise ValueError(f"{phase} decisions changed, got SHA-256 {digest.hexdigest()}")


def replay(group):
    phase, command, paired, count, baseline = group
    # Partial phases may only support individual original case selectors.
    selectors = ("all",) if count == 26 else [f"P{phase[1:]}.{n:02}" for n in range(1, count + 1)]
    diagnostics = bytearray()
    try:
        with TemporaryDirectory() as output:
            for selector in selectors:
                result = subprocess.run([sys.executable, "-B", "tenderctl", *command.split(),
                                         "--case", selector, "--out", output],
                                        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                diagnostics.extend(result.stderr)
                result.check_returncode()
            verify(Path(output), phase, paired, count, baseline)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        # Report the child's diagnostics in phase order even when verification fails.
        error.stderr = bytes(diagnostics)
        raise
    return phase, count, baseline, diagnostics


def main():
    total = 0
    for phase, count, baseline, diagnostics in ordered(replay, GROUPS):
        if diagnostics:
            sys.stderr.buffer.write(diagnostics)
            sys.stderr.buffer.flush()
        print(f"{phase}  {count} cases  {baseline}", flush=True)
        total += count
    print(f"Verified {total} public regression cases.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        if getattr(error, "stderr", None):
            sys.stderr.buffer.write(error.stderr)
        parser.error(str(error))
