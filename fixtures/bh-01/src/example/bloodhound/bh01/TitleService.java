package example.bloodhound.bh01;

import java.util.Map;

public final class TitleService {
    private final JsonHttpClient http;

    public TitleService(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId) {
        Map<String, Object> response = http.get("/catalog/v1/items/" + itemId);
        return Map.of("title", decodeTitle(response));
    }

    private static String decodeTitle(Map<String, Object> response) {
        return (String) response.get("title");
    }
}
