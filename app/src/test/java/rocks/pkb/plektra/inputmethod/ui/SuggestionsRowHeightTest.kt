package rocks.pkb.plektra.inputmethod.ui

import org.junit.Assert.assertEquals
import org.junit.Test
import rocks.pkb.plektra.inputmethod.suggestions.ui.BASE_HEIGHT_DP
import rocks.pkb.plektra.inputmethod.suggestions.ui.SLIM_BASE_HEIGHT_DP
import rocks.pkb.plektra.inputmethod.suggestions.ui.baseHeightDpForProfile
import rocks.pkb.plektra.inputmethod.suggestions.ui.computeSuggestionsRowHeightPx

class SuggestionsRowHeightTest {

    private val density = 2f // px per dp; pure-function tests use a fixed density.

    @Test fun baseHeightSelectsNormal() {
        assertEquals(BASE_HEIGHT_DP, baseHeightDpForProfile(slimActive = false), 0f)
    }

    @Test fun baseHeightSelectsSlim() {
        assertEquals(SLIM_BASE_HEIGHT_DP, baseHeightDpForProfile(slimActive = true), 0f)
    }

    @Test fun normalAtUnitScale() {
        // 36dp × 2 px/dp = 72px
        assertEquals(72, computeSuggestionsRowHeightPx(1.0f, slimActive = false, density = density))
    }

    @Test fun slimAtUnitScale() {
        // 28dp × 2 px/dp = 56px
        assertEquals(56, computeSuggestionsRowHeightPx(1.0f, slimActive = true, density = density))
    }

    @Test fun slimAtLowerClamp() {
        // 28dp × 0.65 × 2 px/dp = 36.4 → 36
        assertEquals(36, computeSuggestionsRowHeightPx(0.65f, slimActive = true, density = density))
    }

    @Test fun slimAtUpperClamp() {
        // 28dp × 1.6 × 2 px/dp = 89.6 → 89
        assertEquals(89, computeSuggestionsRowHeightPx(1.6f, slimActive = true, density = density))
    }

    @Test fun normalClampsBelowFloor() {
        // Passing 0.5 must clamp to 0.65; 36 × 0.65 × 2 = 46.8 → 46
        assertEquals(46, computeSuggestionsRowHeightPx(0.5f, slimActive = false, density = density))
    }

    @Test fun normalClampsAboveCeiling() {
        // Passing 2.0 must clamp to 1.6; 36 × 1.6 × 2 = 115.2 → 115
        assertEquals(115, computeSuggestionsRowHeightPx(2.0f, slimActive = false, density = density))
    }

    @Test fun slimIsAlwaysShorterThanNormal() {
        // Sanity: for every scale in the supported range, Slim < Normal.
        for (scaleStep in 0..16) {
            val scale = 0.65f + (1.6f - 0.65f) * scaleStep / 16f
            val normal = computeSuggestionsRowHeightPx(scale, slimActive = false, density = density)
            val slim = computeSuggestionsRowHeightPx(scale, slimActive = true, density = density)
            assert(slim < normal) {
                "Slim must stay shorter than Normal; got slim=$slim normal=$normal at scale=$scale"
            }
        }
    }
}
