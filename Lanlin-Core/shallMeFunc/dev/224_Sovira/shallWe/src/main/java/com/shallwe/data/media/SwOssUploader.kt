package com.shallwe.data.media

import android.content.Context
import android.graphics.Bitmap
import android.media.MediaMetadataRetriever
import java.io.ByteArrayOutputStream
import com.alibaba.sdk.android.oss.OSSClient
import com.alibaba.sdk.android.oss.callback.OSSCompletedCallback
import com.alibaba.sdk.android.oss.common.auth.OSSStsTokenCredentialProvider
import com.alibaba.sdk.android.oss.model.PutObjectRequest
import com.alibaba.sdk.android.oss.model.PutObjectResult
import com.shallwe.net.SwShallWeRepository
import kotlinx.coroutines.suspendCancellableCoroutine
import java.util.UUID
import kotlin.coroutines.resume

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwOssUploader(
    private val swVarContext: Context,
    private val swVarRemote: SwShallWeRepository,
) {
    suspend fun swFuncUpload(path: String, video: Boolean, userId: String): String? {
        val auth = swVarRemote.swFuncOssAuth().body()?.takeIf { it.swFuncIsSuccess() }?.swVarData ?: return null
        val client = OSSClient(
            swVarContext,
            "oss-us-east-1.aliyuncs.com",
            OSSStsTokenCredentialProvider(auth.swVarAccessKeyId, auth.swVarAccessKeySecret, auth.swVarSecurityToken),
        )
        val stamp = if (userId.isBlank()) UUID.randomUUID().toString().take(6) else userId
        val folder = if (video) "vio" else "pic"
        val key = "$folder/$stamp${(Math.random() * 1000).toInt()}${System.currentTimeMillis()}${if (video) ".mp4" else ".jpg"}"
        return swFuncPut(client, key, path, null)
    }

    suspend fun swFuncUploadAvatar(path: String, userId: String): String? {
        val auth = swVarRemote.swFuncOssAuth().body()?.takeIf { it.swFuncIsSuccess() }?.swVarData ?: return null
        val client = OSSClient(
            swVarContext,
            "oss-us-east-1.aliyuncs.com",
            OSSStsTokenCredentialProvider(auth.swVarAccessKeyId, auth.swVarAccessKeySecret, auth.swVarSecurityToken),
        )
        val stamp = if (userId.isBlank()) UUID.randomUUID().toString().take(6) else userId
        val key = "headPic/$stamp${(Math.random() * 1000).toInt()}${System.currentTimeMillis()}.jpg"
        return swFuncPut(client, key, path, null)
    }

    suspend fun swFuncUploadBytes(bytes: ByteArray, objectKey: String): String? {
        val auth = swVarRemote.swFuncOssAuth().body()?.takeIf { it.swFuncIsSuccess() }?.swVarData ?: return null
        val client = OSSClient(
            swVarContext,
            "oss-us-east-1.aliyuncs.com",
            OSSStsTokenCredentialProvider(auth.swVarAccessKeyId, auth.swVarAccessKeySecret, auth.swVarSecurityToken),
        )
        return swFuncPut(client, objectKey, null, bytes)
    }

    fun swFuncVideoCover(path: String): Pair<Long, ByteArray?> {
        val retriever = MediaMetadataRetriever()
        return try {
            retriever.setDataSource(path)
            val duration = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
            val frame = retriever.getFrameAtTime(0)
            val bytes = frame?.let { bitmap ->
                ByteArrayOutputStream().use { stream ->
                    bitmap.compress(Bitmap.CompressFormat.JPEG, 80, stream)
                    stream.toByteArray()
                }
            }
            duration to bytes
        } catch (_: Exception) {
            0L to null
        } finally {
            runCatching { retriever.release() }
        }
    }

    private suspend fun swFuncPut(client: OSSClient, key: String, path: String?, bytes: ByteArray?): String? {
        val request = when {
            bytes != null -> PutObjectRequest("julan-as", key, bytes)
            path != null -> PutObjectRequest("julan-as", key, path)
            else -> return null
        }
        return suspendCancellableCoroutine { continuation ->
            client.asyncPutObject(
                request,
                object : OSSCompletedCallback<PutObjectRequest, PutObjectResult> {
                    override fun onSuccess(request: PutObjectRequest?, result: PutObjectResult?) {
                        if (continuation.isActive) continuation.resume(key)
                    }

                    override fun onFailure(
                        request: PutObjectRequest?,
                        clientException: com.alibaba.sdk.android.oss.ClientException?,
                        serviceException: com.alibaba.sdk.android.oss.ServiceException?,
                    ) {
                        if (continuation.isActive) continuation.resume(null)
                    }
                },
            )
        }
    }
}
