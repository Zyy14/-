package com.shallwe.data.im

import android.content.Context
import com.shallwe.data.db.SwSessionStore
import com.shallwe.data.network.SwEnv
import com.shallwe.host.SwHostConfig
import com.shallwe.domain.social.SwChatItem
import com.shallwe.domain.social.SwIncomingChat
import com.shallwe.domain.social.SwThreadItem
import com.shallwe.net.ext.toJson
import com.shallwe.net.model.SwChatExtraModel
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
import com.shallwe.im.content.SwVideoMessage
import com.shallwe.net.ext.swFuncToImageUrl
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

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwImClient(
    private val swVarContext: Context,
    private val swVarSession: SwSessionStore,
) : IRongCoreListener.ConnectionStatusListener, OnReceiveMessageWrapperListener() {
    private val swVarScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val swVarConnectLock = Mutex()
    private val swVarIncoming = MutableSharedFlow<SwIncomingChat>(extraBufferCapacity = 64)
    private var swVarReady = false
    private var swVarListening = false

    fun swFuncIncoming(): SharedFlow<SwIncomingChat> = swVarIncoming

    fun swFuncInit() {
        if (swVarReady) return
        if (SwHostConfig.swVarSyncImWhenHostConnected) {
            swFuncListen()
            swVarReady = true
            return
        }
        val area = if (SwEnv.swFuncImUsesBeijing(swVarContext)) {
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
        RongCoreClient.init(swVarContext, SwEnv.swFuncImAppKey(swVarContext), option)
        swVarReady = true
    }

    fun swFuncConnectLater() {
        swVarScope.launch { swFuncConnect() }
    }

    fun swFuncListenFromHost() {
        swFuncInit()
        swFuncListen()
    }

    suspend fun swFuncConnect(): Boolean = swVarConnectLock.withLock {
        withContext(Dispatchers.Main.immediate) {
            swFuncInit()
            if (SwHostConfig.swVarSyncImWhenHostConnected) {
                val status = RongCoreClient.getInstance().currentConnectionStatus
                return@withContext status == IRongCoreListener.ConnectionStatusListener.ConnectionStatus.CONNECTED
            }
            val token = swVarSession.swFuncCurrent()?.swVarImToken.orEmpty()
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
                    messages.orEmpty().mapNotNull { it.swFuncToLine() }.reversed()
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
            SwVideoMessage.obtain(packed)
        } else {
            val uri = Uri.parse(objectKey)
            ImageMessage.obtain(uri).apply { mediaUrl = uri }
        }
        return swFuncDeliver(relationId, payload, extra)
    }

    private fun swFuncExtra(userId: String, nickname: String, avatar: String, source: String, msgId: String?): SwChatExtraModel {
        val session = swVarSession.swFuncCurrent()
        return SwChatExtraModel(
            userId1 = session?.swVarUserId?.toString().orEmpty(),
            name1 = session?.swVarNickname.orEmpty(),
            headPic1 = session?.swVarHeadPic.orEmpty(),
            userId2 = userId,
            name2 = nickname,
            headPic2 = avatar,
            source = source,
            isPrivate = "False",
            tzId1 = TimeZone.getDefault().id,
            msgId = msgId.orEmpty(),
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
            .setPushTitle(extra.name1)
            .setPushContent(pushContent)
            .setPushData(pushData)
            .setAndroidConfig(
                AndroidConfig.Builder()
                    .setFcmImageUrl(extra.headPic1.swFuncToImageUrl())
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
        swVarScope.launch {
            swVarIncoming.emit(SwIncomingChat(swVarRelationId = relationId, swVarItem = line))
        }
    }

    fun swFuncRemoveConversation(relationId: String) {
        if (relationId.isBlank()) return
        RongCoreClient.getInstance().removeConversation(
            Conversation.ConversationType.GROUP,
            relationId,
            object : IRongCoreCallback.ResultCallback<Boolean>() {
                override fun onSuccess(success: Boolean?) = Unit
                override fun onError(error: IRongCoreEnum.CoreErrorCode?) = Unit
            },
        )
    }

    private fun swFuncListen() {
        if (swVarListening) return
        RongCoreClient.addConnectionStatusListener(this)
        RongCoreClient.addOnReceiveMessageListener(this)
        swVarListening = true
    }

    private fun Conversation.swFuncToThread(): SwThreadItem? {
        val relationId = targetId.orEmpty()
        if (relationId.isEmpty()) return null
        val content = latestMessage
        val extra = content?.extra.swFuncReadExtra()
        val mineId = swVarSession.swFuncCurrent()?.swVarUserId?.toString().orEmpty()
        val outgoing = when {
            mineId.isNotBlank() && senderUserId == mineId -> true
            mineId.isNotBlank() && !senderUserId.isNullOrBlank() -> false
            else -> latestMessageDirection == Message.MessageDirection.SEND
        }
        val peer = extra.swFuncPeer(mineId, outgoing)
        val userId = peer.id.ifBlank { relationId }
        val nickname = peer.name.ifBlank { "Member" }
        val avatar = peer.avatar.swFuncToImageUrl()
        val last = when (content) {
            is TextMessage -> content.content.orEmpty()
            is ImageMessage -> "Photo"
            else -> if (content.swFuncVideoBody() != null) "Video" else ""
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
            else -> {
                val raw = payload.swFuncVideoBody() ?: return null
                val packed = raw.swFuncReadExtra()
                val url = packed?.optString("url").orEmpty().ifBlank { raw }.swFuncChatUrl()
                val cover = packed?.optString("cover").orEmpty().swFuncChatUrl()
                if (url.isBlank()) null else SwChatItem(swVarId = id, swVarMine = mine, swVarBody = url, swVarKind = "Video", swVarCover = cover)
            }
        }
    }

    private data class SwPeer(val id: String, val name: String, val avatar: String) {
        fun usable() = id.isNotBlank() || name.isNotBlank()
    }

    private fun JSONObject?.swFuncPeer(mineId: String, outgoing: Boolean): SwPeer {
        val first = SwPeer(this?.optString("userId1").orEmpty(), this?.optString("name1").orEmpty(), this?.optString("headPic1").orEmpty())
        val second = SwPeer(this?.optString("userId2").orEmpty(), this?.optString("name2").orEmpty(), this?.optString("headPic2").orEmpty())
        if (mineId.isNotBlank()) {
            val firstMine = first.id == mineId
            val secondMine = second.id == mineId
            if (firstMine && second.usable() && !secondMine) return second
            if (secondMine && first.usable() && !firstMine) return first
            if (firstMine || secondMine) return SwPeer("", "", "")
        }
        val primary = if (outgoing) second else first
        val fallback = if (outgoing) first else second
        return if (primary.usable()) primary else fallback
    }

    private fun MessageContent?.swFuncVideoBody(): String? {
        if (this is SwVideoMessage) return content
        val payload = this ?: return null
        val tag = payload.javaClass.getAnnotation(io.rong.imlib.MessageTag::class.java)?.value
        if (tag != "AS:VideoMsg") return null
        return runCatching { payload.javaClass.getMethod("getContent").invoke(payload) as? String }.getOrNull()
    }

    private fun String.swFuncChatUrl(): String {
        if (isBlank() || startsWith("http") || startsWith("/") || startsWith("content:") || startsWith("file:")) return this
        return swFuncToImageUrl()
    }

    private fun String?.swFuncReadExtra(): JSONObject? {
        if (isNullOrBlank()) return null
        return runCatching { JSONObject(this) }.getOrNull()
    }
}
