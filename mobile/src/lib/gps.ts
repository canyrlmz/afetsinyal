// GPS konumu (internet gerektirmez). İzin yoksa veya süre dolarsa null.
import * as Location from "expo-location";

import type { Konum } from "./api";

export async function quickGps(timeoutMs = 10000): Promise<Konum | null> {
  try {
    const perm = await Location.requestForegroundPermissionsAsync();
    if (perm.status !== "granted") return null;
    const fresh = Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
    const timeout = new Promise<null>((r) => setTimeout(() => r(null), timeoutMs));
    const pos = (await Promise.race([fresh, timeout]))
      ?? (await Location.getLastKnownPositionAsync({ maxAge: 10 * 60 * 1000 }));
    return pos ? { lat: pos.coords.latitude, lon: pos.coords.longitude, kaynak: "gps" } : null;
  } catch {
    return null;
  }
}
