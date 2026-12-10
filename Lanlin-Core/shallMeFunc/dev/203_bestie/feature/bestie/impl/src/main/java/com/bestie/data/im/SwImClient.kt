package com.bestie.data.im

import android.content.Context
import com.bestie.data.db.SwSessionStore
import com.bestie.data.network.SwEnv
import com.bestie.host.SwHostConfig
import com.bestie.domain.social.SwChatItem
import com.bestie.domain.social.SwIncomingChat
import com.bestie.domain.social.SwThreadItem
import com.bestie.net.ext.toJson
import com.bestie.net.model.SwChatExtraModel
import io.rong.imlib.IRongCoreCallback
import io.rong.imlib.IRongCoreEnum
import io.rong.imlib.IRongCoreListener
import io.rong.imlib.RongCoreClient
import io.rong.imlib.listener.OnReceiveMessageWrapperListener
import io.rong.imlib.model.AndroidConfig
import io.rong.imlib.model.Conversation
import io.rong.imlib.model.HistoryMessageOption
import io.rong.imlib.model.InitOption
import io.rong.imlib.model.Message
import io.rong.imlib.model.MessagePushConfig
import io.rong.imlib.model.ReceivedProfile
import com.bestie.im.content.SwVideoMessage
import com.bestie.net.ext.toImageUrl
import io.rong.imlib.model.MessageContent
import io.rong.message.ImageMessage
import io.rong.message.TextMessage
import android.net.Uri
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.util.TimeZone
import kotlin.coroutines.resume


class SwImClient(
    private val context: Context,
    private val session: SwSessionStore,
) : IRongCoreListener.ConnectionStatusListener, OnReceiveMessageWrapperListener() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val connectLock = Mutex()
    private val incomingEvents = MutableSharedFlow<SwIncomingChat>(extraBufferCapacity = 64)
    private var ready = false
    private var listening = false

    fun swFuncIncoming(): SharedFlow<SwIncomingChat> = incomingEvents

    fun swFuncInit() {
        if (ready) return
        if (SwHostConfig.swVarSyncImWhenHostConnected) {
            runCatching { RongCoreClient.registerMessageType(listOf(SwVideoMessage::class.java)) }
            swFuncListen()
            ready = true
            return
        }
        val area = if (SwEnv.swFuncImUsesBeijing(context)) {
            InitOption.AreaCode.BJ
        } else {
            InitOption.AreaCode.NA
        }
        val option = InitOption.Builder()
            .setAreaCode(area)
            .enablePush(false)
            .build()
        RongCoreClient.getInstance().enableSingleProcess(true)
        runCatching { RongCoreClient.registerMessageType(listOf(SwVideoMessage::class.java)) }
        RongCoreClient.init(context, SwEnv.swFuncImAppKey(context), option)
        ready = true
    }

    fun swFuncConnectLater() {
        scope.launch { swFuncConnect() }
    }

    fun swFuncListenFromHost() {
        swFuncInit()
        swFuncListen()
    }

    suspend fun swFuncConnect(): Boolean {
        session.swFuncAwaitReady()
        return connectLock.withLock {
        withContext(Dispatchers.Main.immediate) {
            swFuncInit()
            if (SwHostConfig.swVarSyncImWhenHostConnected) {
                val status = RongCoreClient.getInstance().currentConnectionStatus
                return@withContext status == IRongCoreListener.ConnectionStatusListener.ConnectionStatus.CONNECTED
            }
            val token = session.swFuncCurrent()?.swVarImToken.orEmpty()
            if (token.isEmpty()) return@withContext false
            val status = RongCoreClient.getInstance().currentConnectionStatus
            if (status == IRongCoreListener.ConnectionStatusListener.ConnectionStatus.CONNECTED) {
                swFuncListen()
                return@withContext true
            }
            swFuncListen()
            suspendCancellableCoroutine { continuation ->
                RongCoreClient.connect(token, object : IRongCoreCallback.ConnectCallback() {
                    override fun onSuccess(userId: String?) {
                        if (continuation.isActive) continuation.resume(true)
                    }

                    override fun onError(error: IRongCoreEnum.ConnectionErrorCode?) {
                        val connected = error == IRongCoreEnum.ConnectionErrorCode.RC_CONNECTION_EXIST
                        if (continuation.isActive) continuation.resume(connected)
                    }

                    override fun onDatabaseOpened(code: IRongCoreEnum.DatabaseOpenStatus?) = Unit
                })
            }
        }
        }
    }

    suspend fun swFuncThreads(): List<SwThreadItem> {
        if (!swFuncConnect()) return emptyList()
        return suspendCancellableCoroutine { continuation ->
            RongCoreClient.getInstance().getConversationList(
                object : IRongCoreCallback.ResultCallback<List<Conversation>>() {
                    override fun onSuccess(conversations: List<Conversation>?) {
                        val threads = conversations.orEmpty().mapNotNull { it.swFuncToThread() }
                        if (continuation.isActive) continuation.resume(threads)
                    }

                    override fun onError(error: IRongCoreEnum.CoreErrorCode?) {
                        if (continuation.isActive) continuation.resume(emptyList())
                    }
                },
                Conversation.ConversationType.GROUP,
            )
        }
    }

    suspend fun swFuncHistory(relationId: String): List<SwChatItem> {
        if (relationId.isBlank() || !swFuncConnect()) return emptyList()
        return suspendCancellableCoroutine { continuation ->
            val option = HistoryMessageOption(0L, 30, HistoryMessageOption.PullOrder.DESCEND)
            RongCoreClient.getInstance().getMessages(
                Conversation.ConversationType.GROUP,
                relationId,
                option,
            ) { messages, error ->
                val lines = if (error == IRongCoreEnum.CoreErrorCode.SUCCESS) {
                    messages.orEmpty().mapNotNull { it.swFuncToLine() }.asReversed()
                } else {
                    emptyList()
                }
                if (continuation.isActive) continuation.resume(lines)
            }
        }
    }

    suspend fun swFuncSendText(
        relationId: String,
        userId: String,
        nickname: String,
        avatar: String,
        source: String,
        body: String,
        msgId: String?,
    ): Boolean {
        if (relationId.isBlank() || body.isBlank() || !swFuncConnect()) return false
        val extra = swFuncExtra(userId, nickname, avatar, source, msgId)
        val text = TextMessage.obtain(body)
        return swFuncDeliver(relationId, text, extra)
    }

    suspend fun swFuncSendMedia(
        relationId: String,
        userId: String,
        nickname: String,
        avatar: String,
        source: String,
        video: Boolean,
        objectKey: String,
        cover: String,
        duration: Long,
        msgId: String?,
    ): Boolean {
        if (relationId.isBlank() || objectKey.isBlank() || !swFuncConnect()) return false
        val extra = swFuncExtra(userId, nickname, avatar, source, msgId)
        val payload: MessageContent = if (video) {
            val packed = JSONObject()
                .put("url", objectKey)
                .put("duration", duration)
                .put("cover", cover)
                .toString()
            SwVideoMessage.swFuncObtain(packed)
        } else {
            val uri = Uri.parse(objectKey)
            ImageMessage.obtain(uri).apply { mediaUrl = uri }
        }
        return swFuncDeliver(relationId, payload, extra)
    }

    private fun swFuncExtra(userId: String, nickname: String, avatar: String, source: String, msgId: String?): SwChatExtraModel {
        val saved = session.swFuncCurrent()
        return SwChatExtraModel(
            swVarUserId1 = saved?.swVarUserId?.toString().orEmpty(),
            swVarName1 = saved?.swVarNickname.orEmpty(),
            swVarHeadPic1 = saved?.swVarHeadPic.orEmpty(),
            swVarUserId2 = userId,
            swVarName2 = nickname,
            swVarHeadPic2 = avatar,
            swVarSource = source,
            swVarIsPrivate = "False",
            swVarTzId1 = TimeZone.getDefault().id,
            swVarMsgId = msgId.orEmpty(),
        )
    }

    private suspend fun swFuncDeliver(relationId: String, payload: MessageContent, extra: SwChatExtraModel): Boolean {
        val pushContent = "You got a new message."
        val pushData = JSONObject().put("touchType", "Chat").put("touchValue", relationId).toString()
        payload.extra = extra.toJson()
        val message = Message.obtain(relationId, Conversation.ConversationType.GROUP, payload)
        message.isCanIncludeExpansion = true
        message.setExpansion(hashMapOf())
        message.messagePushConfig = MessagePushConfig.Builder()
            .setPushTitle(extra.swVarName1)
            .setPushContent(pushContent)
            .setPushData(pushData)
            .setAndroidConfig(
                AndroidConfig.Builder()
                    .setFcmImageUrl(extra.swVarHeadPic1.toImageUrl())
                    .build(),
            )
            .build()
        return suspendCancellableCoroutine { continuation ->
            RongCoreClient.getInstance().sendMessage(
                message,
                pushContent,
                pushData,
                object : IRongCoreCallback.ISendMessageCallback {
                    override fun onAttached(message: Message?) = Unit

                    override fun onSuccess(message: Message?) {
                        if (continuation.isActive) continuation.resume(true)
                    }

                    override fun onError(message: Message?, error: IRongCoreEnum.CoreErrorCode?) {
                        if (continuation.isActive) continuation.resume(false)
                    }
                },
            )
        }
    }

    override fun onChanged(status: IRongCoreListener.ConnectionStatusListener.ConnectionStatus?) = Unit

    override fun onReceivedMessage(message: Message?, profile: ReceivedProfile?) {
        if (message?.conversationType != Conversation.ConversationType.GROUP) return
        val line = message.swFuncToLine() ?: return
        val relationId = message.targetId.orEmpty()
        if (relationId.isEmpty()) return
        scope.launch {
            incomingEvents.emit(SwIncomingChat(swVarRelationId = relationId, swVarItem = line))
        }
    }

    private fun swFuncListen() {
        if (listening) return
        RongCoreClient.addConnectionStatusListener(this)
        RongCoreClient.addOnReceiveMessageListener(this)
        listening = true
    }

    private fun Conversation.swFuncToThread(): SwThreadItem? {
        val relationId = targetId.orEmpty()
        if (relationId.isEmpty()) return null
        val content = latestMessage
        val extra = content?.extra.swFuncReadExtra()
        val outgoing = latestMessageDirection == Message.MessageDirection.SEND
        val userId = extra.swFuncOther("userId1", "userId2", outgoing).ifBlank { relationId }
        val nickname = extra.swFuncOther("name1", "name2", outgoing).ifBlank { "Member" }
        val avatar = extra.swFuncOther("headPic1", "headPic2", outgoing).toImageUrl()
        val last = when (content) {
            is TextMessage -> content.content.orEmpty()
            is ImageMessage -> "Photo"
            is SwVideoMessage -> "Video"
            else -> ""
        }
        return SwThreadItem(
            swVarUserId = userId,
            swVarRelationId = relationId,
            swVarNickname = nickname,
            swVarAvatar = avatar,
            swVarLastMessage = last,
            swVarOnline = false,
        )
    }

    private fun Message.swFuncToLine(): SwChatItem? {
        val mine = messageDirection == Message.MessageDirection.SEND
        val id = uId?.takeIf { it.isNotBlank() } ?: "$sentTime-${content?.javaClass?.simpleName.orEmpty()}"
        return when (val payload = content) {
            is TextMessage -> {
                val body = payload.content.orEmpty()
                if (body.isEmpty()) null else SwChatItem(swVarId = id, swVarMine = mine, swVarBody = body)
            }
            is ImageMessage -> {
                val url = payload.remoteUri?.toString().orEmpty()
                    .ifBlank { payload.mediaUrl?.toString().orEmpty() }
                    .swFuncChatUrl()
                if (url.isBlank()) null else SwChatItem(swVarId = id, swVarMine = mine, swVarBody = url, swVarKind = "Pic")
            }
            is SwVideoMessage -> {
                val packed = payload.swFuncGetContent().swFuncReadExtra()
                val url = packed?.optString("url").orEmpty().ifBlank { payload.swFuncGetContent().orEmpty() }.swFuncChatUrl()
                val cover = packed?.optString("cover").orEmpty().swFuncChatUrl()
                if (url.isBlank()) null else SwChatItem(swVarId = id, swVarMine = mine, swVarBody = url, swVarKind = "Video", swVarCover = cover)
            }
            else -> null
        }
    }

    private fun JSONObject?.swFuncOther(selfKey: String, otherKey: String, outgoing: Boolean): String {
        val primary = if (outgoing) otherKey else selfKey
        val fallback = if (outgoing) selfKey else otherKey
        return this?.optString(primary).orEmpty().ifBlank { this?.optString(fallback).orEmpty() }
    }

    private fun String.swFuncChatUrl(): String {
        if (isBlank() || startsWith("http") || startsWith("/") || startsWith("content:") || startsWith("file:")) return this
        return toImageUrl()
    }

    private fun String?.swFuncReadExtra(): JSONObject? {
        if (isNullOrBlank()) return null
        return runCatching { JSONObject(this) }.getOrNull()
    }
}
