package systems.fluxo.player

import android.net.Network
import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.util.Locale
import kotlin.random.Random

internal object ReverseDns {
    private const val PTR = 12
    private const val INTERNET = 1
    private const val HEADER_SIZE = 12

    fun fluxoLocalHostname(network: Network, dns: Inet4Address, address: Inet4Address): String? {
        val query = ptrQuery(address, Random.nextInt(0x10000))
        return try {
            DatagramSocket().use { socket ->
                network.bindSocket(socket)
                socket.connect(dns, 53)
                socket.soTimeout = 850
                socket.send(DatagramPacket(query, query.size))
                val response = DatagramPacket(ByteArray(512), 512)
                socket.receive(response)
                parsePtr(query, response.data.copyOf(response.length))
            }
        } catch (_: IOException) {
            null
        }
    }

    internal fun ptrQuery(address: Inet4Address, id: Int): ByteArray {
        val octets = address.address.reversed().map { (it.toInt() and 0xff).toString() }
        val bytes = ByteArrayOutputStream()
        DataOutputStream(bytes).use { output ->
            output.writeShort(id)
            output.writeShort(0) // Ask the LAN DNS server for its own record, without recursion.
            output.writeShort(1)
            repeat(3) { output.writeShort(0) }
            for (part in octets + listOf("in-addr", "arpa")) {
                output.writeByte(part.length)
                output.writeBytes(part)
            }
            output.writeByte(0)
            output.writeShort(PTR)
            output.writeShort(INTERNET)
        }
        return bytes.toByteArray()
    }

    internal fun parsePtr(query: ByteArray, response: ByteArray): String? {
        if (response.size < query.size || response.word(0) != query.word(0) ||
            (response.word(2) and 0x820f) != 0x8000 || response.word(4) != 1 ||
            (HEADER_SIZE until query.size).any { response[it] != query[it] }) return null
        var offset = query.size
        repeat(response.word(6)) {
            val owner = response.nameAt(offset) ?: return null
            offset = owner.next
            if (offset > response.size - 10) return null
            val length = response.word(offset + 8)
            val start = offset + 10
            if (length > response.size - start) return null
            if (response.word(offset) == PTR && response.word(offset + 2) == INTERNET) {
                val name = response.nameAt(start) ?: return null
                val host = name.value.lowercase(Locale.ROOT).removeSuffix(".local")
                if (name.next == start + length && fluxoIdHost.matches(host)) return "$host.local"
            }
            offset = start + length
        }
        return null
    }

    private data class Name(val value: String, val next: Int)

    private fun ByteArray.nameAt(offset: Int): Name? {
        var cursor = offset
        var afterPointer = -1
        val labels = mutableListOf<String>()
        repeat(128) {
            if (cursor !in indices) return null
            val size = this[cursor].toInt() and 0xff
            if (size == 0) return Name(labels.joinToString("."), if (afterPointer >= 0) afterPointer else cursor + 1)
            if (size and 0xc0 == 0xc0) {
                if (cursor == lastIndex) return null
                val pointer = word(cursor) and 0x3fff
                if (pointer >= cursor) return null
                if (afterPointer < 0) afterPointer = cursor + 2
                cursor = pointer
            } else {
                if (size > 63 || size > this.size - cursor - 1) return null
                labels += String(this, cursor + 1, size, Charsets.US_ASCII)
                cursor += size + 1
            }
        }
        return null
    }

    private fun ByteArray.word(offset: Int): Int =
        ((this[offset].toInt() and 0xff) shl 8) or (this[offset + 1].toInt() and 0xff)

    private val fluxoIdHost = Regex("fluxo-[0-9]{4}")
}
