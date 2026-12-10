package com.shallwe.data.network

import android.util.Base64
import java.security.KeyFactory
import java.security.spec.X509EncodedKeySpec
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.spec.SecretKeySpec

object SwNetCrypto {
    fun swFuncRandomSecretKey(): String {
        return try {
            UUID.randomUUID().toString().replace("-", "").substring(0, 16)
        } catch (_: Exception) {
            "Q1A2Z3W4S5X6E7D8"
        }
    }

    fun swFuncEncryptKey(params: String, publicKey: String): String {
        val keyBytes = Base64.decode(publicKey.toByteArray(), Base64.NO_WRAP)
        val cipher = Cipher.getInstance("RSA/ECB/PKCS1Padding")
        cipher.init(Cipher.ENCRYPT_MODE, KeyFactory.getInstance("RSA").generatePublic(X509EncodedKeySpec(keyBytes)))
        val encrypted = cipher.doFinal(params.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(encrypted, Base64.NO_WRAP)
    }

    fun swFuncEncrypt(params: String, secretKey: String): String {
        val cipher = swFuncAes(Cipher.ENCRYPT_MODE, secretKey)
        val encrypted = cipher.doFinal(params.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(encrypted, Base64.NO_WRAP)
    }

    fun swFuncDecrypt(params: String, secretKey: String): String {
        val cipher = swFuncAes(Cipher.DECRYPT_MODE, secretKey)
        val decoded = Base64.decode(params.toByteArray(), Base64.NO_WRAP)
        return String(cipher.doFinal(decoded), Charsets.UTF_8)
    }

    private fun swFuncAes(mode: Int, secretKey: String): Cipher {
        val keyBytes = secretKey.toByteArray(Charsets.US_ASCII).copyOf(16)
        val cipher = Cipher.getInstance("AES/ECB/PKCS5Padding")
        cipher.init(mode, SecretKeySpec(keyBytes, "AES"))
        return cipher
    }
}
