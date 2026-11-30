package example.bloodhound.bh01;

import java.util.Map;

public final class CatalogService {
    public Map<String, Object> item(String itemId) {
        return Map.of(
                "id", itemId,
                "title", "Paper Lantern",
                "location", "North Pier",
                "availability", "AVAILABLE");
    }
}
