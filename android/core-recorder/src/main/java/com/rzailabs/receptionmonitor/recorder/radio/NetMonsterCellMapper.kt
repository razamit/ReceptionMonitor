package com.rzailabs.receptionmonitor.recorder.radio

import cz.mroczis.netmonster.core.model.cell.CellCdma
import cz.mroczis.netmonster.core.model.cell.CellGsm
import cz.mroczis.netmonster.core.model.cell.CellLte
import cz.mroczis.netmonster.core.model.cell.CellNr
import cz.mroczis.netmonster.core.model.cell.CellTdscdma
import cz.mroczis.netmonster.core.model.cell.CellWcdma
import cz.mroczis.netmonster.core.model.cell.ICell
import cz.mroczis.netmonster.core.model.connection.PrimaryConnection
import cz.mroczis.netmonster.core.model.connection.SecondaryConnection
import kotlin.math.roundToInt

/**
 * NetMonster Core cells to [CellSnapshot]. NetMonster has already dropped values
 * outside its own plausible ranges and worked out the band from the channel number.
 * Only LTE and NR carry identity and quality values into the schema; 2G and 3G (shut
 * down in Israel) give their technology and RSSI only.
 */
object NetMonsterCellMapper {

    fun map(cells: List<ICell>): List<CellSnapshot> = cells.mapNotNull(::map)

    fun map(cell: ICell): CellSnapshot? {
        val role = when (cell.connectionStatus) {
            is PrimaryConnection -> CellRole.PRIMARY
            is SecondaryConnection -> CellRole.SECONDARY
            else -> CellRole.NEIGHBOUR
        }
        return when (cell) {
            is CellLte -> CellSnapshot(
                rat = CellRat.LTE,
                role = role,
                cellId = cell.eci?.toLong(),
                pci = cell.pci,
                tac = cell.tac,
                arfcn = cell.band?.downlinkEarfcn,
                band = cell.band?.number,
                bandwidthKhz = cell.bandwidth,
                rsrp = cell.signal.rsrp?.roundToInt(),
                rsrq = cell.signal.rsrq?.roundToInt(),
                rssi = cell.signal.rssi,
                sinr = cell.signal.snr?.roundToInt(),
                cqi = cell.signal.cqi,
                timingAdvance = cell.signal.timingAdvance,
                timestampMs = cell.timestamp,
            )
            is CellNr -> CellSnapshot(
                rat = CellRat.NR,
                role = role,
                cellId = cell.nci,
                pci = cell.pci,
                tac = cell.tac,
                arfcn = cell.band?.downlinkArfcn,
                band = cell.band?.number,
                ssRsrp = cell.signal.ssRsrp,
                ssRsrq = cell.signal.ssRsrq,
                ssSinr = cell.signal.ssSinr,
                timingAdvance = cell.signal.timingAdvance,
                timestampMs = cell.timestamp,
            )
            is CellGsm -> CellSnapshot(CellRat.GSM, role, rssi = cell.signal.rssi, timestampMs = cell.timestamp)
            is CellWcdma -> CellSnapshot(CellRat.WCDMA, role, rssi = cell.signal.rssi, timestampMs = cell.timestamp)
            is CellTdscdma -> CellSnapshot(CellRat.TDSCDMA, role, timestampMs = cell.timestamp)
            is CellCdma -> CellSnapshot(CellRat.CDMA, role, timestampMs = cell.timestamp)
            else -> null
        }
    }
}
