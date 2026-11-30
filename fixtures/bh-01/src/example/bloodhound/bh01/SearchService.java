package example.bloodhound.bh01;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Map;

public final class SearchService {
    private final JsonHttpClient http;

    public SearchService(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId) {
        String catalogPath = String.format("/catalog/v1/items/%s", itemId);
        Map<String, Object> response = http.get(catalogPath);
        String location = (String) response.get("location");
        String indexPath = "/index/v1/items";
        if (location != null) {
            indexPath += "?location=" + URLEncoder.encode(location, StandardCharsets.UTF_8);
        }
        return http.get(indexPath);
    }
}
