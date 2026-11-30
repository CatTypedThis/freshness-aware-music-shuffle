package org.kirill.freshshuffle.history

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.JsonReader
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.EncounterId
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.PoolKind
import org.kirill.freshshuffle.model.RouteMode
import org.kirill.freshshuffle.model.RoutingPolicy
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/*
 * Routing between pools: which listening reaches which destination, and how a
 * routing change is applied to saved listening.
 *
 * Each route initially inherits its general default or explicitly selects
 * none, partial or full. Explicit exceptions win, including when the general
 * default is off. The source pool always receives its own listening normally;
 * only containing destinations receive authorized imports.
 */

/** One directed source/destination pair. */
data class Route(val source: PoolId, val destination: PoolId)

/**
 * A half-open range of saved action ordinals over selected routes:
 * [startSeq, endSeq) over the original ordinals of source facts.
 */
data class HistoryScope(val routes: List<Route>, val startSeq: Int, val endSeq: Int) {
    val destinations: Set<PoolId> get() = routes.map { it.destination }.toSet()

    fun toJson(): JsonObject = CanonicalJson.obj(
        "routes" to CanonicalJson.arr(routes.map { r -> CanonicalJson.arr(listOf(r.source.json, r.destination.json)) }),
        "start_seq" to CanonicalJson.num(startSeq),
        "end_seq" to CanonicalJson.num(endSeq),
    )

    companion object {
        private const val BAD_ROUTE = "history routes must name distinct existing source/destination pools"

        /** Reads a scope as supplied. A malformed shape is a contract refusal, not a parse crash. */
        fun fromJson(o: JsonObject): HistoryScope {
            val r = JsonReader(o)
            if (r.keys != setOf("routes", "start_seq", "end_seq")) {
                throw ContractException("history scope needs routes and a half-open action sequence range")
            }
            val routes = ArrayList<Route>()
            for (item in r.arr("routes")) {
                val pair = item as? JsonArray ?: throw ContractException(BAD_ROUTE)
                if (pair.size != 2) throw ContractException(BAD_ROUTE)
                routes += Route(PoolId(poolName(pair[0])), PoolId(poolName(pair[1])))
            }
            val start = r.intOrNull("start_seq") ?: throw ContractException("history range must be saved action ordinals")
            val end = r.intOrNull("end_seq") ?: throw ContractException("history range must be saved action ordinals")
            return HistoryScope(routes, start, end)
        }

        private fun poolName(element: JsonElement): String =
            (element as? JsonPrimitive)?.takeIf { it.isString }?.content ?: throw ContractException(BAD_ROUTE)
    }
}

/**
 * A request to reapply a routing policy to saved listening: the replacement
 * policy, the canonical scope, the cutoff and the operation's identity.
 */
data class HistoryApplication(
    val operationId: String,
    val policy: RoutingPolicy,
    val scope: HistoryScope,
    val cutoff: Int,
)

/** The effective route from a source pool to a destination pool. */
typealias RouteResolver = (source: PoolId, destination: PoolId) -> RouteMode

/** The outcome of applying a routing change to saved listening. */
data class ProjectionResult(val pools: Map<PoolId, Pool>, val shadowSha256: String)

object HistoryRouting {
    /**
     * The effective route for one source/destination pair under one policy.
     * An explicit exception for that route wins; otherwise the destination's
     * general default applies. A pool's own listening is always direct (full).
     */
    fun resolve(policy: RoutingPolicy, source: PoolId, destination: PoolId, destinationKind: PoolKind): RouteMode {
        if (source == destination) return RouteMode.FULL
        for (o in policy.overrides) {
            if (o.source == source && o.destination == destination) return o.mode
        }
        return if (destinationKind == PoolKind.ALL_SONGS) policy.generalAllSongs else policy.generalPlaylists
    }

    /** Routes for the pools as they are now, under one policy. */
    fun resolverFor(policy: RoutingPolicy, pools: Map<PoolId, Pool>): RouteResolver = { source, destination ->
        resolve(policy, source, destination, pools.getValue(destination).kind)
    }

    /**
     * The canonical scope of one application. Without a supplied scope, only
     * routes whose effective mode differs between the old and new policy are
     * selected, over [0, cutoff); a general change therefore preserves
     * explicit exceptions. Route pairs are canonicalized and deduplicated.
     */
    fun selectScope(
        supplied: HistoryScope?,
        current: RoutingPolicy,
        replacement: RoutingPolicy,
        pools: Map<PoolId, Pool>,
        cutoff: Int,
    ): HistoryScope {
        val raw = supplied ?: run {
            val ids = pools.keys.sortedBy { it.value }
            val changed = ArrayList<Route>()
            for (s in ids) for (d in ids) {
                if (s == d) continue
                val kind = pools.getValue(d).kind
                if (resolve(current, s, d, kind) != resolve(replacement, s, d, kind)) changed += Route(s, d)
            }
            HistoryScope(changed, 0, cutoff)
        }
        if (raw.startSeq < 0 || raw.startSeq > raw.endSeq || raw.endSeq > cutoff) {
            throw ContractException("history range must be saved action ordinals")
        }
        for (r in raw.routes) {
            if (r.source == r.destination || r.source !in pools || r.destination !in pools) {
                throw ContractException("history routes must name distinct existing source/destination pools")
            }
        }
        val canonical = raw.routes.distinct().sortedWith(compareBy<Route>({ it.source }, { it.destination }))
        return HistoryScope(canonical, raw.startSeq, raw.endSeq)
    }

    /**
     * Rebuild destination state from the retained source facts, in original
     * order, selecting for each fact the latest saved route/range application
     * that covers it; unmatched facts keep their encounter's original policy.
     *
     * Only the selected destinations are rebuilt. Every other pool is returned
     * as an untouched copy of its live state. A source qualification is never
     * recomputed, an import is never imported again, and direct credit is
     * replayed from its recorded increments so tombstones and changed cycle
     * numbers do not erase later direct listening.
     */
    fun reproject(state: HistoryState, request: HistoryApplication): ProjectionResult {
        val world = HistoryState.create(state.tracks.values, state.declarations, state.policy, state.claimPolicy)
        val applications = state.facts.filterIsInstance<SourceFact.HistoryApplied>().map { saved ->
            HistoryApplication("history-${saved.seq}", saved.policy, saved.scope, saved.cutoff)
        } + request
        // Per encounter: destinations already given a partial effect.
        val touched = HashMap<EncounterId, MutableSet<PoolId>>()
        for (fact in state.facts) {
            if (fact.seq >= request.cutoff) break
            world.seq = fact.seq // claims keep their original opening ordinal
            when (fact) {
                is SourceFact.Membership -> world.applyMembership(fact.pool, fact.add, fact.remove, null)
                is SourceFact.Credit -> world.poolState(fact.pool, fact.trackId).credit += fact.seconds
                is SourceFact.Meaningful -> world.sourceMeaningful(
                    fact.trackId, fact.pool, fact.ms, scopedResolver(fact, applications, world), null,
                    touched.getOrPut(fact.encounterId) { LinkedHashSet() },
                )
                is SourceFact.Qualified -> world.sourceQualified(
                    fact.trackId, fact.pool, fact.ms, scopedResolver(fact, applications, world), null, fact.how,
                    touched.getOrPut(fact.encounterId) { LinkedHashSet() },
                )
                else -> Unit
            }
        }
        val destinations = request.scope.destinations
        val published = LinkedHashMap<PoolId, Pool>()
        for ((id, pool) in world.poolsById) {
            published[id] = if (id in destinations) pool else state.poolsById.getValue(id).deepCopy()
        }
        return ProjectionResult(published, poolChecksum(published))
    }

    /** For one fact, the policy of the latest matching saved route/range application, else its own. */
    private fun scopedResolver(fact: SourceFact, applications: List<HistoryApplication>, world: HistoryState): RouteResolver {
        val own = when (fact) {
            is SourceFact.Meaningful -> fact.policy
            is SourceFact.Qualified -> fact.policy
            else -> world.policy
        }
        return { source, destination ->
            var selected = own
            for (applied in applications) {
                val scope = applied.scope
                if (scope.startSeq <= fact.seq && fact.seq < scope.endSeq && Route(source, destination) in scope.routes) {
                    selected = applied.policy
                }
            }
            resolve(selected, source, destination, world.poolsById.getValue(destination).kind)
        }
    }

    internal fun poolChecksum(pools: Map<PoolId, Pool>): String =
        CanonicalJson.digest(CanonicalJson.obj(pools.keys.sortedBy { it.value }.map { it.value to pools.getValue(it).toJson() }))
}
