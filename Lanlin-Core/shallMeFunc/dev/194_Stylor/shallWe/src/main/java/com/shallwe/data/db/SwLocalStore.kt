package com.shallwe.data.db

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwLocalStore(
    private val swVarDatabase: SwDatabase,
) {
    fun swFuncFavoriteIds(): Set<String> {
        return swVarDatabase.sessionQueries.selectFavorites().executeAsList().toSet()
    }

    fun swFuncToggleFavorite(userId: String) {
        val queries = swVarDatabase.sessionQueries
        if (queries.selectFavorites().executeAsList().contains(userId)) {
            queries.deleteFavorite(userId)
        } else {
            queries.insertFavorite(userId)
        }
    }

    fun swFuncPref(key: String): String? {
        return swVarDatabase.sessionQueries.selectPref(key).executeAsOneOrNull()
    }

    fun swFuncPutPref(key: String, value: String) {
        swVarDatabase.sessionQueries.upsertPref(key, value)
    }

    fun swFuncThreads(): List<SwThreadRow> {
        return swVarDatabase.sessionQueries.selectThreads().executeAsList().map { row ->
            SwThreadRow(
                swVarUserId = row.userId,
                swVarRelationId = row.relationId,
                swVarNickname = row.nickname,
                swVarAvatar = row.avatar,
                swVarLastMessage = row.lastMessage,
                swVarUpdatedAt = row.updatedAt,
            )
        }
    }

    fun swFuncSaveThread(userId: String, relationId: String, nickname: String, avatar: String, lastMessage: String) {
        val existing = swFuncThreads().firstOrNull { it.swVarUserId == userId }
        swVarDatabase.sessionQueries.upsertThread(
            user_id = userId,
            relation_id = relationId.ifBlank { existing?.swVarRelationId.orEmpty() },
            nickname = nickname.ifBlank { existing?.swVarNickname.orEmpty() },
            avatar = avatar.ifBlank { existing?.swVarAvatar.orEmpty() },
            last_message = lastMessage.ifBlank { existing?.swVarLastMessage.orEmpty() },
            updated_at = System.currentTimeMillis(),
        )
    }

    fun swFuncDeleteThread(relationId: String, userId: String) {
        swVarDatabase.sessionQueries.deleteThread(relationId, userId)
        if (relationId.isNotBlank()) swVarDatabase.sessionQueries.deleteThreadMessages(relationId)
    }

    fun swFuncBlocked(): List<com.shallwe.domain.social.SwBlockedPerson> {
        val raw = swFuncPref("blocked").orEmpty()
        val array = runCatching { org.json.JSONArray(raw) }.getOrNull() ?: return emptyList()
        return buildList {
            for (index in 0 until array.length()) {
                val row = array.optJSONObject(index) ?: continue
                add(
                    com.shallwe.domain.social.SwBlockedPerson(
                        swVarUserId = row.optString("userId"),
                        swVarNickname = row.optString("nickname"),
                        swVarAvatar = row.optString("avatar"),
                        swVarRelationId = row.optString("relationId"),
                    ),
                )
            }
        }
    }

    fun swFuncRememberBlocked(userId: String, nickname: String, avatar: String, relationId: String) {
        if (userId.isBlank()) return
        val next = swFuncBlocked().filterNot { it.swVarUserId == userId }
        val saved = listOf(
            com.shallwe.domain.social.SwBlockedPerson(userId, nickname, avatar, relationId),
        ) + next
        val array = org.json.JSONArray()
        saved.forEach { person ->
            array.put(
                org.json.JSONObject()
                    .put("userId", person.swVarUserId)
                    .put("nickname", person.swVarNickname)
                    .put("avatar", person.swVarAvatar)
                    .put("relationId", person.swVarRelationId),
            )
        }
        swFuncPutPref("blocked", array.toString())
    }

    fun swFuncMessages(relationId: String): List<SwChatLine> {
        return swVarDatabase.sessionQueries.selectMessages(relationId).executeAsList().map { row ->
            SwChatLine(
                swVarId = row.id,
                swVarMine = row.mine == 1L,
                swVarBody = row.body,
                swVarCreatedAt = row.createdAt,
            )
        }
    }

    fun swFuncSaveMessage(relationId: String, mine: Boolean, body: String) {
        swVarDatabase.sessionQueries.insertMessage(
            id = java.util.UUID.randomUUID().toString(),
            relation_id = relationId,
            mine = if (mine) 1L else 0L,
            body = body,
            created_at = System.currentTimeMillis(),
        )
    }
}

data class SwThreadRow(
    val swVarUserId: String,
    val swVarRelationId: String,
    val swVarNickname: String,
    val swVarAvatar: String,
    val swVarLastMessage: String,
    val swVarUpdatedAt: Long,
)

data class SwChatLine(
    val swVarId: String,
    val swVarMine: Boolean,
    val swVarBody: String,
    val swVarCreatedAt: Long,
)
