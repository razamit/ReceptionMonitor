package com.rzailabs.receptionmonitor.privacy

/**
 * The on-track test for the recorder's end rules (plan section 3: a recording ends 15
 * min after its last on-track fix). A fix is on track when F1 accepts its accuracy and
 * mock flag and F2 classes it "on" against the bundled geometry. The fix age and the
 * duplicate check are the recorder's business: it judges each fix by its own time.
 */
class CorridorJudge(bundle: GeometryBundle, params: FilterParams) {
    private val bundleRef = bundle
    private val p = params
    private val classifier = TickClassifier(bundle, params)

    fun isOnTrack(lat: Double, lon: Double, accuracyM: Double?, isMock: Boolean): Boolean {
        val acc = accuracyM ?: return false
        if (!lat.isFinite() || !lon.isFinite() || !acc.isFinite()) return false
        if (acc > p.f1MaxAccuracyM) return false
        if (p.f1RejectMock && isMock) return false
        return classifier.corridorClass(bundleRef.nearestTrack(lat, lon), acc) == TickClass.ON
    }
}
