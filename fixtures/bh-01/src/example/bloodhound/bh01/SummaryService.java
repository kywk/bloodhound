package example.bloodhound.bh01;

import java.util.Map;

public final class SummaryService {
    private final JsonHttpClient http;

    public SummaryService(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId) {
        Map<String, Object> response = http.get("/catalog/v1/items/" + itemId);
        String title = (String) response.get("title");
        String region = (String) response.get("location");
        return region == null ? Map.of("title", title) : Map.of("title", title, "region", region);
    }
}
