"""Additional Java syntax and evidence beyond the BH-01 replay sources."""

import os
import tempfile
import unittest
from pathlib import Path

from dogstack.snapshot import validate_snapshot

from bloodhound.knowledge import Version, reader_from_grant
from bloodhound_report.adapter import DogstackAdapter, Selection
from bloodhound_report.demo import demo_grant
from dogstack_replay import ADMIN_ENV, CONSUMER, DATASET, add_consumer, database, import_snapshots
from bloodhound.extractor import extract_java_snapshots


SOURCE = """\
package example.evidence;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.Map;

public final class SampleService {
    interface Client { Map<String, Object> get(String url); }
    interface TypedClient { WireItem get(String url); }
    record WireItem(@JsonProperty("location") String region) {}
    record View(String region) {}

    private final Client http = null;
    private final TypedClient typed = null;

    public Map<String, Object> catalog(String id) {
        return Map.of("location", "North Pier", "title", "Paper Lantern");
    }

    public Map<String, Object> builder(String id) {
        StringBuilder url = new StringBuilder("/catalog");
        StringBuilder alias = url;
        alias.append("/items/").append(id);
        View dto = decode(http.get(url.toString()));
        String region = dto.region();
        if (region != null) {
            var search = new StringBuffer("/lookup/items").append("?scope=");
            search.append(URLEncoder.encode(region, StandardCharsets.UTF_8));
            http.get(search.toString());
        }
        return Map.of("label", region == null ? "empty" : region.toUpperCase(Locale.ROOT));
    }

    private static View decode(Map<String, Object> body) {
        return new View((String) body.get("lo" + "cation"));
    }

    public Map<String, Object> typed(String id) {
        return Map.of("region", typed.get(String.format(Locale.ROOT, "/catalog/items/%s", id)).region());
    }

    public Map<String, Object> twice(String id) {
        return Map.of("one", fetch(id), "two", fetch(id));
    }

    private Object fetch(String id) {
        return http.get("/catalog/items/" + id).get("location");
    }

    public Map<String, Object> opaque(String path) {
        return http.get(path);
    }

    public Map<String, Object> unsafe(String id) {
        var body = http.get("/catalog/items/" + id);
        body.clear();
        return Map.of("title", body.get("title"));
    }

    public Map<String, Object> lookup(String scope) {
        return Map.of("selected", scope);
    }

    public Map<String, Object> observer(String id) {
        return http.get("/lookup/items?scope=" + id);
    }
}
"""

ANNOTATION = """\
package com.fasterxml.jackson.annotation;

import java.lang.annotation.ElementType;
import java.lang.annotation.Target;

@Target(ElementType.RECORD_COMPONENT)
public @interface JsonProperty { String value(); }
"""


def operation(name, route, outputs, *, inputs=()):
    return {"id": name, "provider": name, "protocol": "http", "method": "GET", "route": route,
            "inputs": [list(path) for path in inputs], "outputs": [list(path) for path in outputs]}


@unittest.skipUnless(os.environ.get(ADMIN_ENV), f"請設定 {ADMIN_ENV}")
class JavaExtractorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "SampleService.java").write_text(SOURCE, encoding="utf-8")
            (root / "JsonProperty.java").write_text(ANNOTATION, encoding="utf-8")
            class_name = "example.evidence.SampleService"
            ops = [
                operation("catalog", "/catalog/items/{id}", (("location",), ("title",))),
                operation("builder", "/builder/items/{id}", (("label",),)),
                operation("typed", "/typed/items/{id}", (("region",),)),
                operation("twice", "/twice/items/{id}", (("one",), ("two",))),
                operation("opaque", "/opaque", ()),
                operation("unsafe", "/unsafe/items/{id}", (("title",),)),
                operation("lookup", "/lookup/items", (("selected",),), inputs=(("query", "scope"),)),
                operation("observer", "/observer/items/{id}", (("selected",),), inputs=(("path", "id"),)),
            ]
            profiles = {
                op["id"]: {"service": op["provider"], "handlers": {
                    op["id"]: {"method": f"{class_name}#{op['id']}(java.lang.String)"},
                }} for op in ops
            }
            profiles["lookup"]["handlers"]["lookup"]["parameters"] = {"scope": ["query", "scope"]}
            profiles["observer"]["handlers"]["observer"]["parameters"] = {"id": ["path", "id"]}
            config = {
                "repo": "example/synthetic-evidence", "audiences": ["staff"], "sources": ["."], "operations": ops, "snapshots": profiles,
                "http_clients": {
                    f"{class_name}.Client#get(java.lang.String)": {"method": "GET", "response": "decoded_map"},
                    f"{class_name}.TypedClient#get(java.lang.String)": {"method": "GET", "response": "decoded_record"},
                },
            }
            cls.snapshots = extract_java_snapshots(root, config, profiles, commit="b" * 40)

        admin, role = cls.enterClassContext(database())
        admin.execute("INSERT INTO dataset VALUES (%s, 'demo-owner')", (DATASET,))
        dsn = add_consumer(admin, role)
        import_snapshots(admin, role, cls.snapshots)
        cls.adapter = DogstackAdapter(
            versions={handle: Version(item["service"], item["commit"]) for handle, item in cls.snapshots.items()},
            dsn=dsn, identity=reader_from_grant(demo_grant(), CONSUMER),
        )

    def analyze(self, consumer):
        validate_snapshot(self.snapshots[consumer])
        return self.adapter.analyze(Selection(("catalog", consumer)), {
            "providerSnapshot": "catalog", "operation": "catalog", "direction": "response",
            "field": "location", "kind": "remove",
        })

    def test_builder_alias_and_record_component_keep_two_derived_uses(self):
        report = self.analyze("builder")
        self.assertEqual(report["coverage_gaps"], [])
        self.assertEqual(len(report["results"]), 2)
        hops = {}
        for row in report["results"]:
            self.assertEqual(row["status"], "affected")
            hop, = row["hops"]
            self.assertEqual(hop["kind"], "derive")
            hops[row["stop"]] = hop
        output = hops["consumer_output"]
        self.assertEqual(output["to"]["path"], ["label"])
        self.assertTrue(any({"path": ["location"], "alias": ["region"]} in item.get("aliases", [])
                            for item in output["evidence"]))
        self.assertTrue(any("toUpperCase" in SOURCE.splitlines()[item["line"] - 1] for item in output["evidence"]))
        sink = hops["request_sink"]
        self.assertEqual(sink["sink"]["path"], ["query", "scope"])
        self.assertTrue(any(item["parameters"].get("presence") == "always" for item in sink["evidence"]))

    def test_record_annotation_resolves_wire_name(self):
        rows = self.analyze("typed")["results"]
        row, = rows
        self.assertEqual(row["status"], "affected")
        hop, = row["hops"]
        self.assertEqual(hop["from"]["path"], ["location"])
        self.assertEqual(hop["to"]["path"], ["region"])
        self.assertTrue(any({"path": ["location"], "alias": ["region"]} in item.get("aliases", [])
                            for item in hop["evidence"]))

    def test_same_helper_location_keeps_distinct_call_sites(self):
        rows = self.analyze("twice")["results"]
        self.assertEqual(len(rows), 2)
        hops = [row["hops"][0] for row in rows]
        self.assertEqual({tuple(hop["to"]["path"]) for hop in hops}, {("one",), ("two",)})
        self.assertEqual(len({hop["call_site"] for hop in hops}), 2)

    def test_dynamic_route_and_unmodeled_mutation_are_unknown(self):
        for consumer, reason in (("opaque", "unresolved_route"), ("unsafe", "unresolved_call")):
            with self.subTest(consumer=consumer):
                report = self.analyze(consumer)
                self.assertEqual({row["status"] for row in report["results"]}, {"unknown"})
                self.assertEqual({gap["kind"] for gap in report["coverage_gaps"]}, {reason})

    def test_derived_request_tracks_receiver_but_does_not_join_independent_caller(self):
        scope = Selection(("catalog", "builder", "lookup", "observer"))
        report = self.adapter.analyze(scope, {"providerSnapshot": "catalog", "operation": "catalog", "direction": "response",
                                 "field": "location", "kind": "remove"})
        receiver, = [row for row in report["results"] if row["snapshot"] == "lookup"]
        self.assertEqual(receiver["hops"][-1]["to"]["path"], ["selected"])
        self.assertEqual(receiver["stop"], "handler_output")
        self.assertNotIn("observer", {row["snapshot"] for row in report["results"]})

        change = {"providerSnapshot": "lookup", "operation": "lookup", "direction": "request",
                  "field": ["query", "scope"], "kind": "remove"}
        rows = self.adapter.analyze(scope, change)["results"]
        self.assertEqual({row["snapshot"] for row in rows if row["status"] == "affected"},
                         {"builder", "lookup", "observer"})
        widening = self.adapter.analyze(scope, dict(change, kind="add_enum_value", value="extra"))["results"]
        self.assertEqual({row["status"] for row in widening}, {"unknown"})


if __name__ == "__main__":
    unittest.main()
