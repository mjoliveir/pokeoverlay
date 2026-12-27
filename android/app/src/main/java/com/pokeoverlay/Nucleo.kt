package com.pokeoverlay

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import android.system.Os
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import org.json.JSONArray
import java.nio.ByteBuffer
import java.util.concurrent.TimeUnit

/** Liga o Kotlin ao código em Python, que é o mesmo do computador. Tudo aqui roda fora da thread da interface. */
class Nucleo(ctx: Context, private val aoMudar: () -> Unit) {
    private val leitor = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
    private val motor: PyObject

    init {
        synchronized(Nucleo::class.java) {
            if (!Python.isStarted()) {
                Os.setenv("XDG_DATA_HOME", ctx.filesDir.path, true)
                Python.start(AndroidPlatform(ctx.applicationContext))
            }
        }
        motor = Python.getInstance().getModule("pokeoverlay.movel").callAttr("criar", this)
    }

    /** Chamado pelo Python: lê os textos de uma imagem RGBA e devolve [[texto, x0, y0, x1, y1], ...]. */
    @Suppress("unused")
    fun ler(rgba: ByteArray, largura: Int, altura: Int): String {
        // O ML Kit recusa imagens com lado menor que 32.
        val b = Bitmap.createBitmap(maxOf(largura, 32), maxOf(altura, 32), Bitmap.Config.ARGB_8888)
        b.eraseColor(-1)
        val origem = Bitmap.createBitmap(largura, altura, Bitmap.Config.ARGB_8888)
        origem.copyPixelsFromBuffer(ByteBuffer.wrap(rgba))
        android.graphics.Canvas(b).drawBitmap(origem, 0f, 0f, null)
        origem.recycle()
        val achado = Tasks.await(leitor.process(InputImage.fromBitmap(b, 0)), 20, TimeUnit.SECONDS)
        b.recycle()
        val out = JSONArray()
        for (bloco in achado.textBlocks) for (ln in bloco.lines) ln.boundingBox?.let {
            out.put(JSONArray().put(ln.text).put(it.left).put(it.top).put(it.right).put(it.bottom))
        }
        return out.toString()
    }

    @Suppress("unused")
    fun mudou() = aoMudar()

    fun quadro(dados: ByteArray, largura: Int, altura: Int, passo: Int, painel: Rect): Boolean =
        motor.callAttr("quadro", dados, largura, altura, passo, painel.left, painel.top, painel.right, painel.bottom).toBoolean()

    fun acao(nome: String, valor: String): String = motor.callAttr("acao", nome, valor).toString()
    fun provar(arquivo: String): String =
        Python.getInstance().getModule("pokeoverlay.movel").callAttr("provar", motor, arquivo).toString()
    fun tela(): String = motor.callAttr("tela").toString()
}
