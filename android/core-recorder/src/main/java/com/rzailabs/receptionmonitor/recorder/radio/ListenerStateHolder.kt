package com.rzailabs.receptionmonitor.recorder.radio

import java.util.concurrent.atomic.AtomicReference

/**
 * Holds the newest listener values. Listener callbacks write from the listener thread,
 * the tick reads from its own; both go through one [AtomicReference] of an immutable
 * [ListenerState], so a reader always sees a whole state and no update is lost.
 *
 * Each registration gets its own sink from [sinkFor]. [reset] moves to a new
 * generation, after which every sink of an older generation is a no-op, so a callback
 * that was already running for the previous data SIM cannot write into the new state.
 */
class ListenerStateHolder {

    private val state = AtomicReference(ListenerState())

    fun current(): ListenerState = state.get()

    /** Clears all values and starts a new generation. Returns the new generation. */
    fun reset(): Int = state.updateAndGet { ListenerState(generation = it.generation + 1) }.generation

    fun sinkFor(generation: Int): TelephonyEventSink = GenerationSink(generation)

    private fun update(generation: Int, change: (ListenerState) -> ListenerState) {
        state.updateAndGet { if (it.generation == generation) change(it) else it }
    }

    private inner class GenerationSink(private val generation: Int) : TelephonyEventSink {
        override fun onSignal(signal: SignalSnapshot) = update(generation) { it.copy(signal = signal) }
        override fun onService(service: ServiceSnapshot) = update(generation) { it.copy(service = service) }
        override fun onDataConnection(data: DataConnectionSnapshot) = update(generation) { it.copy(data = data) }
        override fun onDisplay(display: DisplaySnapshot) = update(generation) { it.copy(display = display) }
    }
}
