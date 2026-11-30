package example.bloodhound.bh01;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public final class Replay {
    private static final String ITEM_ID = "lantern-1";
    private static final String CATALOG_ITEM = "/catalog/v1/items/" + ITEM_ID;
    private static final String SUMMARY_ITEM = "/summary/v1/items/" + ITEM_ID;
    private static final String RELAY_DIRECT = "/relay/v1/items/" + ITEM_ID + "?callback=false";
    private static final String RELAY_CALLBACK = "/relay/v1/items/" + ITEM_ID + "?callback=true";
    private static final String ENTRY_CALLBACK = "/entry/v1/items/" + ITEM_ID + "?callback=false";
    private static final String INDEX_ITEMS = "/index/v1/items";
    private static final String FILTERED_INDEX_ITEMS = INDEX_ITEMS + "?location=North+Pier";

    private static final Map<String, Object> CATALOG_BODY = new CatalogService().item(ITEM_ID);
    private static final Map<String, Object> TITLE_ONLY = Map.of("title", "Paper Lantern");
    private static final Map<String, Object> SUMMARY_BODY = Map.of("title", "Paper Lantern", "region", "North Pier");

    public static void main(String[] args) {
        List<String> cases = args.length == 0 ? List.of("A", "B", "C", "D", "E") : List.of(args);
        for (String acceptanceCase : cases) {
            switch (acceptanceCase) {
                case "A" -> verifyA();
                case "B" -> verifyB();
                case "C" -> verifyC();
                case "D" -> verifyD();
                case "E" -> verifyE();
                default -> throw new IllegalArgumentException("Expected case A, B, C, D or E. Got " + acceptanceCase);
            }
            System.out.println(acceptanceCase + " PASS");
        }
    }

    private static void verifyA() {
        verifyDirectConsumers(CATALOG_BODY, SUMMARY_BODY, FILTERED_INDEX_ITEMS);
        verifyDirectConsumers(withoutLocation(), TITLE_ONLY, INDEX_ITEMS);
    }

    private static void verifyDirectConsumers(
            Map<String, Object> catalogBody, Map<String, Object> summaryBody, String expectedIndexPath) {
        List<String> requests = new ArrayList<>();
        Map<String, Object> indexBody = Map.of("matches", List.of(ITEM_ID));
        JsonHttpClient http = path -> {
            requests.add(path);
            return switch (path) {
                case CATALOG_ITEM -> catalogBody;
                case FILTERED_INDEX_ITEMS, INDEX_ITEMS -> indexBody;
                default -> throw new AssertionError("Unexpected GET " + path);
            };
        };

        expectEqual(summaryBody, new SummaryService(http).item(ITEM_ID));
        expectEqual(List.of(CATALOG_ITEM), requests);
        requests.clear();
        expectEqual(indexBody, new SearchService(http).item(ITEM_ID));
        expectEqual(List.of(CATALOG_ITEM, expectedIndexPath), requests);
    }

    private static void verifyB() {
        JsonHttpClient before = catalogOnly(CATALOG_BODY);
        JsonHttpClient after = catalogOnly(withoutLocation());
        expectEqual(TITLE_ONLY, new TitleService(before).item(ITEM_ID));
        expectEqual(TITLE_ONLY, new TitleService(after).item(ITEM_ID));

        DynamicFieldService dynamic = new DynamicFieldService(before);
        expectEqual(Map.of("value", "North Pier"), dynamic.item(ITEM_ID, "location"));
        expectEqual(Map.of("value", "Paper Lantern"), dynamic.item(ITEM_ID, "title"));
        expectEqual(Map.of(), new DynamicFieldService(after).item(ITEM_ID, "location"));
    }

    private static void verifyC() {
        Map<String, Object> removed = withoutLocation();
        Map<String, Object> before = Map.of("region", "North Pier", "item", CATALOG_BODY);
        Map<String, Object> after = Map.of("item", removed);
        verifyEntry(CATALOG_BODY, false, before);
        verifyEntry(removed, false, after);
        verifyEntry(CATALOG_BODY, true, before);
        verifyEntry(removed, true, after);
    }

    private static void verifyEntry(
            Map<String, Object> catalogBody, boolean callback, Map<String, Object> expectedEntry) {
        List<String> expectedRequests = callback
                ? List.of(SUMMARY_ITEM, CATALOG_ITEM, RELAY_CALLBACK, ENTRY_CALLBACK,
                        SUMMARY_ITEM, CATALOG_ITEM, RELAY_DIRECT, CATALOG_ITEM)
                : List.of(SUMMARY_ITEM, CATALOG_ITEM, RELAY_DIRECT, CATALOG_ITEM);
        List<String> requests = new ArrayList<>();
        JsonHttpClient http = new JsonHttpClient() {
            @Override
            public Map<String, Object> get(String path) {
                if (requests.size() >= expectedRequests.size()) {
                    throw new AssertionError("Unexpected GET after end of entry trace: " + path);
                }
                requests.add(path);
                return switch (path) {
                    case CATALOG_ITEM -> catalogBody;
                    case SUMMARY_ITEM -> new SummaryService(this).item(ITEM_ID);
                    case RELAY_DIRECT -> callback
                            ? new CallbackRelayService(this).item(ITEM_ID, false)
                            : new RelayService(this).item(ITEM_ID);
                    case RELAY_CALLBACK -> new CallbackRelayService(this).item(ITEM_ID, true);
                    case ENTRY_CALLBACK -> new EntryService(this).item(ITEM_ID, false);
                    default -> throw new AssertionError("Unexpected GET " + path);
                };
            }
        };

        expectEqual(expectedEntry, new EntryService(http).item(ITEM_ID, callback));
        expectEqual(expectedRequests, requests);
    }

    private static void verifyD() {
        SdkTitleService before = new SdkTitleService(new StrictCatalogSdk(catalogOnly(CATALOG_BODY)));
        expectEqual(TITLE_ONLY, before.item(ITEM_ID));

        Map<String, Object> newEnum = new HashMap<>(CATALOG_BODY);
        newEnum.put("availability", "BACKORDERED");
        SdkTitleService after = new SdkTitleService(new StrictCatalogSdk(catalogOnly(Map.copyOf(newEnum))));
        try {
            after.item(ITEM_ID);
            throw new AssertionError("Expected BACKORDERED to fail strict SDK decoding");
        } catch (IllegalArgumentException error) {
            boolean failedAtDecoder = Arrays.stream(error.getStackTrace()).anyMatch(frame ->
                    frame.getClassName().equals(StrictCatalogSdk.class.getName())
                            && frame.getMethodName().equals("decode"));
            if (!failedAtDecoder || !error.getMessage().contains("BACKORDERED")) {
                throw new AssertionError("Expected failure at StrictCatalogSdk.decode for BACKORDERED", error);
            }
        }
    }

    private static void verifyE() {
        JsonHttpClient before = catalogOnly(CATALOG_BODY);
        JsonHttpClient after = catalogOnly(withoutLocation());
        expectEqual(SUMMARY_BODY, new SummaryService(before).item(ITEM_ID));
        expectEqual(TITLE_ONLY, new SummaryService(after).item(ITEM_ID));
        expectEqual(TITLE_ONLY, new SummaryServiceV2(before).item(ITEM_ID));
        expectEqual(TITLE_ONLY, new SummaryServiceV2(after).item(ITEM_ID));

        UnmappedSdkService proxy = new UnmappedSdkService(id -> Map.of("sdkItemId", id));
        expectEqual(Map.of("sdkItemId", ITEM_ID), proxy.item(ITEM_ID));
    }

    private static JsonHttpClient catalogOnly(Map<String, Object> body) {
        return path -> {
            expectEqual(CATALOG_ITEM, path);
            return body;
        };
    }

    private static Map<String, Object> withoutLocation() {
        Map<String, Object> body = new HashMap<>(CATALOG_BODY);
        body.remove("location");
        return Map.copyOf(body);
    }

    private static void expectEqual(Object expected, Object actual) {
        if (!expected.equals(actual)) {
            throw new AssertionError("Expected " + expected + ", got " + actual);
        }
    }
}
