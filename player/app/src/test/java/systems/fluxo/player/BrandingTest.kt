package systems.fluxo.player

import org.junit.Assert.assertEquals
import org.junit.Test

class BrandingTest {
    @Test fun markFollowsWallpaperInBothOrientations() {
        for ((w, h) in listOf(1920 to 1080, 1080 to 1920, 1366 to 768, 820 to 1180, 390 to 844)) {
            val expected = minOf(maxOf(w, h) / 3, w * 2 / 3)
            assertEquals(expected, PlayerBranding.logoWidth(w, h))
            assertEquals(expected, PlayerBranding.logoWidth(2 * w, 2 * h) / 2)
        }
        assertEquals(128, PlayerBranding.logoWidth(4096, 64))
    }
}
