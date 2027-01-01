package com.pokeoverlay

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/** Única tela do app: pede as permissões, liga o overlay e abre o jogo. */
class MainActivity : Activity() {
    private lateinit var texto: TextView
    private lateinit var botao: Button
    private lateinit var parar: Button
    private var seguindo = false        // a pessoa já tocou em começar: depois de cada permissão, continua sozinho

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(s: Bundle?) {
        super.onCreate(s)
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(dp(24), dp(24), dp(24), dp(24))
        }
        fun add(v: android.view.View, cima: Int, w: Int = ViewGroup.LayoutParams.WRAP_CONTENT, h: Int = ViewGroup.LayoutParams.WRAP_CONTENT) =
            col.addView(v, LinearLayout.LayoutParams(w, h).apply { topMargin = dp(cima); gravity = Gravity.CENTER_HORIZONTAL })
        add(ImageView(this).apply { setImageResource(R.mipmap.icone) }, 0, dp(84), dp(84))
        add(TextView(this).apply {
            text = "PokeMMO Helper"; textSize = 24f; setTextColor(Color.WHITE); typeface = Typeface.DEFAULT_BOLD
        }, 10)
        texto = TextView(this).apply {
            textSize = 16f; setTextColor(0xFFC4C9D0.toInt()); gravity = Gravity.CENTER; setLineSpacing(0f, 1.15f)
            maxWidth = dp(420)
        }
        add(texto, 10)
        botao = fazBotao(0xFFF2F3F5.toInt(), 0xFF17191C.toInt()) { seguindo = true; avancar() }
        add(botao, 22, dp(300), dp(56))
        parar = fazBotao(0xFF3A3F47.toInt(), Color.WHITE) {
            stopService(Intent(this, Servico::class.java)); botao.postDelayed({ mostrar() }, 300)
        }.apply { text = "Desligar o overlay" }
        add(parar, 12, dp(300), dp(50))
        setContentView(ScrollView(this).apply {
            isFillViewport = true
            fitsSystemWindows = true
            addView(col, ViewGroup.LayoutParams(-1, -1))
        })
    }

    private fun fazBotao(fundo: Int, cor: Int, f: () -> Unit) = Button(this).apply {
        background = RippleDrawable(ColorStateList.valueOf(0x33FFFFFF),
            GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(fundo) }, null)
        setTextColor(cor); textSize = 17f; isAllCaps = false; typeface = Typeface.DEFAULT_BOLD; stateListAnimator = null
        setOnClickListener { f() }
    }

    override fun onResume() {
        super.onResume()
        mostrar()
        // Voltou da tela de permissão com ela concedida: segue sem pedir outro toque.
        if (seguindo && Settings.canDrawOverlays(this) && !Servico.ligado) avancar()
    }

    private fun mostrar() {
        val jogo = jogo()
        val pode = Settings.canDrawOverlays(this)
        parar.visibility = if (Servico.ligado) android.view.View.VISIBLE else android.view.View.GONE
        botao.text = when {
            Servico.ligado && jogo != null -> "Voltar ao PokeMMO"
            Servico.ligado -> "Overlay ligado"
            jogo != null -> "Jogar com o overlay"
            else -> "Ligar o overlay"
        }
        texto.text = when {
            Servico.ligado -> "Ligado. Toque na Poké Bola que flutua na tela para abrir o painel."
            !pode -> "Primeiro o Android vai pedir para o app aparecer sobre os outros. Procure o PokeMMO Helper na lista, ative e volte."
            else -> "O Android vai pedir para capturar a tela. É assim que o app lê os nomes na batalha. As imagens não saem do celular."
        }
    }

    private fun avancar() {
        when {
            Servico.ligado -> { seguindo = false; abrirJogo() }
            !Settings.canDrawOverlays(this) ->
                startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
            Build.VERSION.SDK_INT >= 33 && !jaPediuAviso() -> {
                getPreferences(MODE_PRIVATE).edit().putBoolean("aviso", true).apply()
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
            }
            else -> {
                seguindo = false
                val m = getSystemService(MediaProjectionManager::class.java)
                @Suppress("DEPRECATION")
                startActivityForResult(if (Build.VERSION.SDK_INT >= 34)
                    m.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
                    else m.createScreenCaptureIntent(), 2)
            }
        }
    }

    private fun jaPediuAviso() = getPreferences(MODE_PRIVATE).getBoolean("aviso", false) ||
        checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    override fun onRequestPermissionsResult(r: Int, p: Array<String>, g: IntArray) = avancar()

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, dados: Intent?) {
        if (req != 2) return
        if (res != RESULT_OK || dados == null) {
            Toast.makeText(this, "Sem a captura de tela o overlay não consegue ler a batalha.", Toast.LENGTH_LONG).show()
            return
        }
        startForegroundService(Intent(this, Servico::class.java).putExtra("codigo", res).putExtra("dados", dados))
        abrirJogo()
        botao.postDelayed({ mostrar() }, 400)
    }

    private fun jogo(): Intent? {
        val i = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val a = packageManager.queryIntentActivities(i, 0).firstOrNull {
            val pac = it.activityInfo.packageName
            pac != packageName && (pac.contains("pokemmo", true) || it.loadLabel(packageManager).toString().equals("PokeMMO", true))
        } ?: return null
        return packageManager.getLaunchIntentForPackage(a.activityInfo.packageName)
    }

    private fun abrirJogo() {
        jogo()?.let { startActivity(it) } ?: moveTaskToBack(true)
    }
}
