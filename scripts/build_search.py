"""Load the policy PDFs into Azure AI Search with integrated vectorisation.

    python3 scripts/build_search.py            # upload, rebuild index, run indexer, check
    python3 scripts/build_search.py --check    # check only

Run policies/build_pdfs.py first. Steps:
  1. Upload every PDF that passed the ingest checks to the private 'policies'
     container, with its metadata (doc id, type, classification, version) as
     blob metadata. Quarantined documents are not uploaded, and any blob not in
     the current set is deleted.
  2. Recreate the data source, index, skillset and indexer. The skillset splits
     each document into overlapping chunks and embeds them with Azure OpenAI;
     the index has a vectoriser, so questions are embedded by the service too.
  3. Run the indexer and wait.
  4. Check: every indexed document has chunks, no quarantined document is
     present, and the OFFICIAL filter hides the OFFICIAL:Sensitive document.

Blobs sit in a folder named for their classification (official/, sensitive/).
A second index, policy-chunks-official, reads only official/: it is the
knowledge source for the Copilot Studio agent, which cannot apply a per-user
filter (docs/phase6-copilot-studio.md).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant import azure as az  # noqa: E402

REPORT = ROOT / "data" / "policies" / "ingest_report.json"
PDF_DIR = ROOT / "data" / "policies" / "pdf"
META_FIELDS = ("doc_id", "title", "doc_type", "classification", "version", "effective")
# (index, name shared by its data source, skillset and indexer, blob folder or None for all)
SETS = ((az.INDEX, "policies", None), (az.INDEX + "-official", "policies-official", "official"))


def blob_name(d) -> str:
    return f"{'official' if d['classification'] == 'OFFICIAL' else 'sensitive'}/{d['file']}"


def sas() -> str:
    return subprocess.run(
        ["az", "storage", "container", "generate-sas", "--account-name", az.STORAGE, "--name", az.CONTAINER,
         "--permissions", "racwdl", "--expiry", time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(time.time() + 3600)),
         "--account-key", subprocess.run(["az", "storage", "account", "keys", "list", "-g", az.RG, "-n", az.STORAGE,
                                          "--query", "[0].value", "-o", "tsv"],
                                         check=True, capture_output=True, text=True).stdout.strip(),
         "-o", "tsv"], check=True, capture_output=True, text=True).stdout.strip()


def upload(report):
    token = sas()
    base = f"https://{az.STORAGE}.blob.core.windows.net/{az.CONTAINER}"
    keep = set()
    for d in report:
        if not d["indexed"]:
            print(f"  skip {d['doc_id']}: quarantined")
            continue
        keep.add(blob_name(d))
        headers = {"x-ms-blob-type": "BlockBlob", "Content-Type": "application/pdf", "x-ms-version": "2023-11-03"}
        headers.update({f"x-ms-meta-{k}": d[k] for k in META_FIELDS})
        az.http("PUT", f"{base}/{urllib.parse.quote(blob_name(d))}?{token}", (PDF_DIR / d["file"]).read_bytes(),
                headers, raw=True)
        print(f"  uploaded {blob_name(d)}")
    listing = az.http("GET", f"{base}?restype=container&comp=list&{token}", headers={"x-ms-version": "2023-11-03"},
                      raw=True).decode()
    import re
    for name in re.findall(r"<Name>([^<]+)</Name>", listing):
        if name not in keep:
            az.http("DELETE", f"{base}/{urllib.parse.quote(name)}?{token}", headers={"x-ms-version": "2023-11-03"},
                    raw=True)
            print(f"  deleted stale blob {name}")


def definitions(index_name: str, item: str, folder: str | None):
    aoai = {"resourceUri": az.AOAI_ENDPOINT.rstrip("/"), "deploymentId": az.EMBED_DEPLOYMENT,
            "apiKey": az.aoai_key(), "modelName": "text-embedding-3-small"}
    meta = lambda n: {"name": n, "type": "Edm.String", "filterable": True, "facetable": True,  # noqa: E731
                      "retrievable": True, "searchable": n == "title"}
    index = {
        "name": index_name,
        "fields": [
            {"name": "chunk_id", "type": "Edm.String", "key": True, "analyzer": "keyword", "searchable": True},
            {"name": "parent_id", "type": "Edm.String", "filterable": True},
            {"name": "chunk", "type": "Edm.String", "searchable": True, "analyzer": "en.microsoft"},
            {"name": "text_vector", "type": "Collection(Edm.Single)", "searchable": True, "retrievable": False,
             "dimensions": 1536, "vectorSearchProfile": "default"},
            *[meta(n) for n in META_FIELDS],
            # Copilot Studio uses this field as the citation for a chunk.
            {"name": "metadata_storage_path", "type": "Edm.String", "retrievable": True},
            # The Fabric data agent shows citations only from a field named url (or path, filePath...).
            {"name": "url", "type": "Edm.String", "retrievable": True},
        ],
        "vectorSearch": {
            "algorithms": [{"name": "hnsw", "kind": "hnsw", "hnswParameters": {"metric": "cosine"}}],
            "vectorizers": [{"name": "aoai", "kind": "azureOpenAI", "azureOpenAIParameters": aoai}],
            "profiles": [{"name": "default", "algorithm": "hnsw", "vectorizer": "aoai"}],
        },
    }
    datasource = {"name": item, "type": "azureblob", "credentials": {"connectionString": az.storage_connection_string()},
                  "container": {"name": az.CONTAINER, **({"query": folder} if folder else {})}}
    skillset = {
        "name": item,
        "description": "Split policy PDFs into overlapping chunks and embed each chunk",
        "skills": [
            {"@odata.type": "#Microsoft.Skills.Text.SplitSkill", "name": "split", "context": "/document",
             "textSplitMode": "pages", "maximumPageLength": 1200, "pageOverlapLength": 200,
             "inputs": [{"name": "text", "source": "/document/content"}],
             "outputs": [{"name": "textItems", "targetName": "pages"}]},
            {"@odata.type": "#Microsoft.Skills.Text.AzureOpenAIEmbeddingSkill", "name": "embed",
             "context": "/document/pages/*", **aoai, "dimensions": 1536,
             "inputs": [{"name": "text", "source": "/document/pages/*"}],
             "outputs": [{"name": "embedding", "targetName": "text_vector"}]},
        ],
        "indexProjections": {
            "selectors": [{
                "targetIndexName": index_name, "parentKeyFieldName": "parent_id", "sourceContext": "/document/pages/*",
                "mappings": [
                    {"name": "chunk", "source": "/document/pages/*"},
                    {"name": "text_vector", "source": "/document/pages/*/text_vector"},
                    *[{"name": n, "source": f"/document/{n}"} for n in META_FIELDS],
                    {"name": "metadata_storage_path", "source": "/document/metadata_storage_path"},
                    {"name": "url", "source": "/document/metadata_storage_path"},
                ],
            }],
            "parameters": {"projectionMode": "skipIndexingParentDocuments"},
        },
    }
    indexer = {"name": item, "dataSourceName": item, "skillsetName": item, "targetIndexName": index_name,
               "parameters": {"configuration": {"dataToExtract": "contentAndMetadata", "parsingMode": "default"}}}
    return datasource, index, skillset, indexer


def rebuild(index_name: str, item: str, folder: str | None):
    print(f"  {index_name}")
    datasource, index, skillset, indexer = definitions(index_name, item, folder)
    for kind, name in (("indexers", item), ("skillsets", item), ("indexes", index_name), ("datasources", item)):
        try:
            az.search_call("DELETE", f"/{kind}/{name}", admin=True)
        except az.HttpError as e:
            if e.status != 404:
                raise
    az.search_call("PUT", f"/datasources/{item}", datasource, admin=True)
    az.search_call("PUT", f"/indexes/{index_name}", index, admin=True)
    az.search_call("PUT", f"/skillsets/{item}", skillset, admin=True)
    try:  # creating an indexer starts its first run; on the Free tier the call can outlast a read timeout
        az.search_call("PUT", f"/indexers/{item}", indexer, admin=True, timeout=240)
    except TimeoutError:
        az.search_call("GET", f"/indexers/{item}", admin=True)  # raises if it was not created
    print("  index, skillset and indexer created; indexer running")
    for _ in range(60):
        time.sleep(5)
        st = az.search_call("GET", f"/indexers/{item}/status", admin=True)
        last = st.get("lastResult") or {}
        if last.get("status") in ("success", "transientFailure", "persistentFailure"):
            print(f"  indexer {last['status']}: {last.get('itemsProcessed')} processed, "
                  f"{last.get('itemsFailed')} failed")
            for e in last.get("errors", []) + last.get("warnings", []):
                print("   ", e.get("key", "")[-60:], e.get("errorMessage") or e.get("message"))
            if last["status"] != "success" or last.get("itemsFailed"):
                sys.exit(1)
            return
    sys.exit("indexer did not finish in 5 minutes")


def check(report, index_name: str, folder: str | None):
    print(f"  {index_name}")
    time.sleep(2)
    ok = True
    facets = az.search_call("POST", f"/indexes/{index_name}/docs/search",
                            {"search": "*", "facets": ["doc_id,count:50"], "top": 0, "count": True})
    counts = {f["value"]: f["count"] for f in facets["@search.facets"]["doc_id"]}
    print(f"  {facets['@odata.count']} chunks across {len(counts)} documents")
    for d in report:
        n = counts.get(d["doc_id"], 0)
        expected = d["indexed"] and (folder is None or blob_name(d).startswith(folder + "/"))
        good = (n > 0) == expected
        ok &= good
        print(f"  {'PASS' if good else 'FAIL'} {d['doc_id']:8} {d['classification']:19} chunks {n}"
              f"{'  (quarantined)' if not d['indexed'] else '  (not in this index)' if not expected else ''}")
    hidden = az.search_call("POST", f"/indexes/{index_name}/docs/search",
                            {"search": "financial abuse discretionary payments", "top": 10, "select": "doc_id",
                             "filter": "classification eq 'OFFICIAL'"})
    leaked = [r["doc_id"] for r in hidden["value"] if r["doc_id"] == "PRO-090"]
    print(f"  {'PASS' if not leaked else 'FAIL'} OFFICIAL filter hides PRO-090")
    tfn = az.search_call("POST", f"/indexes/{index_name}/docs/search", {"search": "\"123 456 782\"", "top": 5})
    print(f"  {'PASS' if not tfn['value'] else 'FAIL'} no tax file number in the index")
    ok &= not leaked and not tfn["value"]
    if not ok:
        sys.exit(1)


def main():
    report = json.loads(REPORT.read_text())
    if "--check" not in sys.argv:
        print("upload")
        upload(report)
        print("rebuild")
        for args in SETS:
            rebuild(*args)
    print("check")
    for index_name, _name, folder in SETS:
        check(report, index_name, folder)


if __name__ == "__main__":
    main()
