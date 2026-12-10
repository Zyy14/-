package com.whispr.im.content

import android.os.Parcel
import android.os.Parcelable
import io.rong.imlib.MessageTag
import io.rong.imlib.model.MessageContent
import org.json.JSONObject

@MessageTag(value = "SW:VidMsg", flag = MessageTag.ISCOUNTED or MessageTag.ISPERSISTED)
class SwVideoMessage : MessageContent {
    var content: String? = ""

    constructor() : super("{}".toByteArray())

    constructor(data: ByteArray) : super(data) {
        val json = runCatching { JSONObject(String(data, Charsets.UTF_8)) }.getOrNull() ?: return
        parseBaseJsonObject(json)
        content = json.optString("content")
    }

    private constructor(parcel: Parcel) : super("{}".toByteArray()) {
        readFromBaseInfoParcel(parcel)
        content = parcel.readString()
    }

    override fun encode(): ByteArray {
        val json = getBaseJsonObject()
        json.put("content", content)
        return json.toString().toByteArray(Charsets.UTF_8)
    }

    override fun writeToParcel(dest: Parcel, flags: Int) {
        writeToBaseInfoParcel(dest)
        dest.writeString(content)
    }

    override fun describeContents(): Int = 0

    companion object {
        fun obtain(content: String): SwVideoMessage = SwVideoMessage().apply { this.content = content }

        @JvmField
        val CREATOR: Parcelable.Creator<SwVideoMessage> = object : Parcelable.Creator<SwVideoMessage> {
            override fun createFromParcel(source: Parcel): SwVideoMessage = SwVideoMessage(source)
            override fun newArray(size: Int): Array<SwVideoMessage?> = arrayOfNulls(size)
        }
    }
}
