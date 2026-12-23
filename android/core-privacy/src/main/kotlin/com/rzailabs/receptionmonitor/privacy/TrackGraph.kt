package com.rzailabs.receptionmonitor.privacy

import java.util.PriorityQueue
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/** A piece of travel along one line, from one chainage to another. */
data class Stretch(val line: Int, val fromM: Double, val toM: Double) {
    val length: Double get() = abs(toM - fromM)
    val dir: Int get() = if (toM > fromM) 1 else -1
}

/**
 * A step or path from [from]. [visits] are all lines it is on in travel order, also one it
 * walks 0 m on (a fix exactly at a junction): progress P crosses a junction between each
 * two of them. [stretches] are the visits that have a length, and [length] is their sum, on
 * a graph path added up from node to node as in the model, so both have the same double.
 */
class Step(val from: TrackPos, val visits: List<Stretch>, val length: Double) {
    val stretches: List<Stretch> = visits.filter { it.fromM != it.toM }

    /** The position at distance [s] along the step, clamped to its ends. */
    fun positionAt(s: Double): TrackPos {
        var left = s.coerceAtLeast(0.0)
        for ((i, st) in stretches.withIndex()) {
            if (left <= st.length || i == stretches.lastIndex) {
                val d = min(left, st.length)
                return TrackPos(st.line, st.fromM + st.dir * d)
            }
            left -= st.length
        }
        return from
    }
}

/**
 * The track graph of SPEC.md section 2: nodes are positions, consecutive nodes on a line
 * are joined by an edge of their chainage difference, and each junction joins its two
 * positions by an edge of length 0. Line ends are nodes.
 */
class TrackGraph(private val bundle: GeometryBundle) {

    private val baseNodes: List<DoubleArray> = bundle.lines.indices.map { li ->
        val l = bundle.lines[li]
        val ms = mutableListOf(l.ms[0], l.lengthM)
        for (j in bundle.junctions) {
            if (j.a == li) ms += j.aM
            if (j.b == li) ms += j.bM
        }
        ms.distinct().sorted().toDoubleArray()
    }

    /**
     * A step between two positions: on the same line the straight stretch, never through
     * the graph; on different lines the shortest graph path. Null when no path exists.
     */
    fun step(a: TrackPos, b: TrackPos): Step? {
        if (a.line == b.line) return Step(a, listOf(Stretch(a.line, a.m, b.m)), abs(b.m - a.m))
        return shortestPath(a, b, null)
    }

    /**
     * The shortest graph path from [from] to [to]. When [leaveDir] is given (+1 or -1),
     * the path must leave [from] along its line in that direction of chainage (F7), so a
     * path to [from] itself does not exist.
     *
     * Two paths of equal length: the one that goes over a junction first (section 2). Real
     * pairs of lines are joined at two places. The lengths are added up from node to node
     * from the start, which gives both paths the same double; the nearer node is settled
     * first and a path is replaced only by a shorter one.
     */
    fun shortestPath(from: TrackPos, to: TrackPos, leaveDir: Int?): Step? {
        // Node list: per line, the base chainages plus the two query positions.
        val lineNodes = baseNodes.mapIndexed { li, base ->
            val extra = mutableListOf<Double>()
            if (from.line == li) extra += from.m
            if (to.line == li) extra += to.m
            if (extra.isEmpty()) base else (base.toList() + extra).distinct().sorted().toDoubleArray()
        }
        val offset = IntArray(lineNodes.size + 1)
        for (i in lineNodes.indices) offset[i + 1] = offset[i] + lineNodes[i].size
        val n = offset.last()
        fun id(line: Int, m: Double): Int {
            val arr = lineNodes[line]
            val k = arr.indexOfFirst { it == m }
            check(k >= 0)
            return offset[line] + k
        }
        val lineOf = IntArray(n)
        val mOf = DoubleArray(n)
        for (li in lineNodes.indices) for (k in lineNodes[li].indices) {
            lineOf[offset[li] + k] = li
            mOf[offset[li] + k] = lineNodes[li][k]
        }
        val adj = Array(n) { mutableListOf<IntArray>() } // [target, kind] kind 0 line, 1 junction
        for (li in lineNodes.indices) for (k in 0 until lineNodes[li].size - 1) {
            val u = offset[li] + k
            adj[u] += intArrayOf(u + 1, 0)
            adj[u + 1] += intArrayOf(u, 0)
        }
        for (j in bundle.junctions) {
            val u = id(j.a, j.aM)
            val v = id(j.b, j.bM)
            adj[u] += intArrayOf(v, 1)
            adj[v] += intArrayOf(u, 1)
        }
        val src = id(from.line, from.m)
        val dst = id(to.line, to.m)
        val dist = DoubleArray(n) { Double.POSITIVE_INFINITY }
        val prev = IntArray(n) { -1 }
        val done = BooleanArray(n)
        dist[src] = 0.0
        val queue = PriorityQueue<Pair<Double, Int>>(compareBy({ it.first }, { it.second }))
        queue += 0.0 to src
        while (queue.isNotEmpty()) {
            val (du, u) = queue.poll()
            if (done[u]) continue
            done[u] = true
            if (u == dst && u != src) break
            for (e in adj[u]) {
                val v = e[0]
                if (u == src && leaveDir != null) {
                    // Only the edge along the line in the leaving direction.
                    if (e[1] != 0 || (mOf[v] - mOf[u]) * leaveDir <= 0) continue
                }
                val w = if (e[1] == 1) 0.0 else abs(mOf[v] - mOf[u])
                if (du + w < dist[v]) {
                    dist[v] = du + w
                    prev[v] = u
                    queue += dist[v] to v
                }
            }
            if (u == dst) break
        }
        if (dist[dst].isInfinite()) return null
        if (src == dst && leaveDir != null) return null
        val nodes = generateSequence(dst) { if (it == src) null else prev[it] }.toList().reversed()
        val visits = mutableListOf<Stretch>()
        for (u in nodes) {
            val last = visits.lastOrNull()
            if (last != null && last.line == lineOf[u]) {
                visits[visits.lastIndex] = Stretch(last.line, last.fromM, mOf[u])
            } else {
                visits += Stretch(lineOf[u], mOf[u], mOf[u])
            }
        }
        return Step(from, visits, dist[dst])
    }

    /** Length of a path that lies outside the tunnel ranges of its lines (F7 open length). */
    fun openLength(step: Step): Double {
        var tunnel = 0.0
        for (st in step.stretches) {
            val lo = min(st.fromM, st.toM)
            val hi = max(st.fromM, st.toM)
            for (r in bundle.lines[st.line].tunnels) {
                val o = min(hi, r[1]) - max(lo, r[0])
                if (o > 0) tunnel += o
            }
        }
        return step.length - tunnel
    }
}
