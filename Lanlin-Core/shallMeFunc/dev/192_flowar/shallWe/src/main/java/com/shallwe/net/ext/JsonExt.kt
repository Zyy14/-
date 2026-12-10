package com.shallwe.net.ext

import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import org.json.JSONArray
import org.json.JSONObject

private val swVarRequestMoshi: Moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()

fun Any?.toJson(): String {
    return when (this) {
        null -> "null"
        is Map<*, *> -> (toJsonValue() as JSONObject).toString()
        else -> swVarRequestMoshi.adapter<Any>(this::class.java).toJson(this)
    }
}

private fun Any?.toJsonValue(): Any {
    return when (this) {
        null -> JSONObject.NULL
        is Map<*, *> -> JSONObject().apply {
            for ((key, value) in this@toJsonValue) {
                put(key.toString(), value.toJsonValue())
            }
        }
        is Iterable<*> -> JSONArray().apply {
            for (item in this@toJsonValue) put(item.toJsonValue())
        }
        else -> this
    }
}
