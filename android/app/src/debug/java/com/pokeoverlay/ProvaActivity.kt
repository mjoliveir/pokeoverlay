package com.pokeoverlay

import android.app.Activity
import android.content.pm.ActivityInfo
import android.graphics.BitmapFactory
import android.os.Bundle
import android.util.Log
import android.view.View
import android.view.WindowManager
import android.widget.ImageView
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

class ProvaActivity : Activity() {
    override fun onCreate(s: Bundle?) {
        super.onCreate(s)
        intent.getStringExtra("casos")?.let { pasta -> casos(File(pasta)) }
        intent.getStringExtra("mostrar")?.let { arq ->
            val b = BitmapFactory.decodeFile(arq)
            requestedOrientation = if (b.width > b.height) ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE else ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
            if (android.os.Build.VERSION.SDK_INT >= 28)
                window.attributes = window.attributes.apply { layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES }
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            setContentView(ImageView(this).apply { setImageBitmap(b); scaleType = ImageView.ScaleType.FIT_XY })
        }
    }

    private fun casos(pasta: File) = thread {
        val out = JSONObject()
        fun grava() {       // a cada caso, para o teste acompanhar
            File(filesDir, "prova.tmp").writeText(out.toString())
            File(filesDir, "prova.tmp").renameTo(File(filesDir, "prova.json"))
        }
        try {
            val n = Nucleo(this) {}
            pasta.listFiles()!!.filter { it.name.endsWith(".png") }.sorted().forEach {
                out.put(it.name, try { JSONObject(n.provar(it.path)) } catch (e: Throwable) { JSONObject().put("erro", Log.getStackTraceString(e)) })
                grava()
            }
        } catch (e: Throwable) { out.put("erro", Log.getStackTraceString(e)) }
        grava()
    }
}
