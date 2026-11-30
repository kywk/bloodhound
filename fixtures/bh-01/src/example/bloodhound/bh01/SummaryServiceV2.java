package example.bloodhound.bh01;

import java.util.Map;

public final class SummaryServiceV2 {
    private final JsonHttpClient http;

    public SummaryServiceV2(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId) {
        Map<String, Object> response = http.get("/catalog/v1/items/" + itemId);
        return Map.of("title", response.get("title"));
    }
}
