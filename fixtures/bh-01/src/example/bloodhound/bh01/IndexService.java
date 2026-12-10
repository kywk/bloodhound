package example.bloodhound.bh01;

import java.util.List;
import java.util.Map;

public final class IndexService {
    public Map<String, Object> items(String location) {
        return Map.of("matches", List.of(location));
    }
}
