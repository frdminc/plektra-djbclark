package rocks.pkb.plektra.inputmethod.suggestions.ui

/**
 * Base heights in dp applied to the suggestions row.
 *
 * `BASE_HEIGHT_DP` is the historical Normal size (36dp, theme-driven). The Slim
 * profile uses a smaller `SLIM_BASE_HEIGHT_DP` so the corner controls (which
 * already sit inside the suggestions row when variations are hidden) and the
 * word row share one compact size. Either way the chosen base is multiplied
 * by the active theme's `suggestionsHeightScale` and clamped to its 0.65–1.6
 * range.
 */
internal const val BASE_HEIGHT_DP: Float = 36f
internal const val SLIM_BASE_HEIGHT_DP: Float = 28f

/**
 * Selects the suggestions row's base height in dp for the active profile.
 *
 * The Normal profile keeps the shared theme-driven size. The Slim profile uses
 * the compact size so the corner buttons and the word row share one height.
 */
internal fun baseHeightDpForProfile(slimActive: Boolean): Float =
    if (slimActive) SLIM_BASE_HEIGHT_DP else BASE_HEIGHT_DP

/**
 * Pure row-height decision used by `FullSuggestionsBar` and unit tests.
 *
 * Returns the integer height in pixels for the suggestions row given the
 * keyboard bar profile, the active theme's `suggestionsHeightScale` and the
 * display density (px per dp). The result already encodes the theme scale
 * clamp and the per-profile base height.
 */
internal fun computeSuggestionsRowHeightPx(
    suggestionsHeightScale: Float,
    slimActive: Boolean,
    density: Float
): Int {
    val clampedScale = suggestionsHeightScale.coerceIn(0.65f, 1.6f)
    val baseDp = baseHeightDpForProfile(slimActive)
    return (baseDp * clampedScale * density).toInt()
}
