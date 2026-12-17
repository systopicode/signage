package systems.fluxo.player

import java.security.GeneralSecurityException
import java.security.KeyPairGenerator
import java.security.Signature
import org.junit.Assert.assertThrows
import org.junit.Test

class OrderTest {
    @Test fun onlyAcceptSignedProjectPayload() {
        val generator = KeyPairGenerator.getInstance("Ed25519")
        val key = generator.generateKeyPair()
        val publicKey = key.public.encoded.takeLast(32).toByteArray()
        val payload = """{"device":"1002"}""".encodeToByteArray()
        val signature = Signature.getInstance("Ed25519").run {
            initSign(key.private)
            update("fluxo-approval-v1\n".encodeToByteArray())
            update(payload)
            sign()
        }
        verifyProjectOrder(publicKey, signature, payload)
        assertThrows(GeneralSecurityException::class.java) {
            verifyProjectOrder(publicKey, signature, payload + 0.toByte())
        }
        assertThrows(GeneralSecurityException::class.java) {
            verifyProjectOrder(generator.generateKeyPair().public.encoded.takeLast(32).toByteArray(), signature, payload)
        }
    }
}
