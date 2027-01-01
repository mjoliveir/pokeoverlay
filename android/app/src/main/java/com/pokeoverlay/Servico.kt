package com.pokeoverlay

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Outline
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.drawable.GradientDrawable
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.util.DisplayMetrics
import android.util.Log
import android.view.Display
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewOutlineProvider
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputMethodManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/** Mantém o ícone e o painel sobre o jogo e lê a tela enquanto estiver ligado. */
class Servico : Service() {
    companion object {
        @Volatile var ligado = false
        private const val PARAR = "parar"
    }

    private val ui = Handler(Looper.getMainLooper())
    private lateinit var wm: WindowManager
    private lateinit var leitura: HandlerThread
    private lateinit var toques: HandlerThread
    private lateinit var hLeitura: Handler
    private lateinit var hToques: Handler
    @Volatile private var nucleo: Nucleo? = null

    private var projecao: MediaProjection? = null
    private var virtual: VirtualDisplay? = null
    @Volatile private var imagens: ImageReader? = null
    @Volatile private var tela = DisplayMetrics()

    private lateinit var icone: Icone
    private lateinit var painel: Painel
    private lateinit var lixo: Lixo
    private lateinit var lpIcone: LayoutParams
    private lateinit var lpPainel: LayoutParams
    private lateinit var lpLixo: LayoutParams
    @Volatile private var aberto = false
    @Volatile private var fim = false
    private var digitando = false
    private var pausado = false

    private fun dp(v: Int) = (v * tela.density).toInt()
    private val deitado get() = tela.widthPixels > tela.heightPixels
    private val prefs by lazy { getSharedPreferences("posicao", Context.MODE_PRIVATE) }

    override fun onBind(i: Intent?): IBinder? = null

    // ---------------------------------------------------------------- início e fim
    override fun onCreate() {
        super.onCreate()
        wm = getSystemService(WindowManager::class.java)
        medir()
        leitura = HandlerThread("leitura").apply { start() }
        toques = HandlerThread("toques").apply { start() }
        hLeitura = Handler(leitura.looper)
        hToques = Handler(toques.looper)
        hToques.post {
            try {
                nucleo = Nucleo(this) { atualizarPainel() }
                atualizarPainel()
            } catch (e: Throwable) {
                Log.e("PokeOverlay", "o núcleo não abriu", e)
            }
        }
        montar()
        getSystemService(DisplayManager::class.java).registerDisplayListener(aoMudarTela, ui)
    }

    override fun onStartCommand(i: Intent?, f: Int, id: Int): Int {
        if (i == null || i.action == PARAR) { stopSelf(); return START_NOT_STICKY }
        avisar("Lendo a batalha. Toque na Poké Bola para ver o painel.")
        @Suppress("DEPRECATION") val dados = i.getParcelableExtra<Intent>("dados")
        if (dados == null) { stopSelf(); return START_NOT_STICKY }
        ligado = true
        soltarCaptura()
        try {
            projecao = getSystemService(MediaProjectionManager::class.java).getMediaProjection(i.getIntExtra("codigo", 0), dados)
            projecao!!.registerCallback(object : MediaProjection.Callback() {
                override fun onStop() { ui.post { if (!fim) pausar() } }
            }, ui)
            capturar()
            pausado = false
            icone.pausado = false
        } catch (e: Exception) {
            Log.e("PokeOverlay", "a captura não começou", e)
            pausar()
        }
        return START_NOT_STICKY
    }

    private fun avisar(texto: String) {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("overlay", "Overlay ligado", NotificationManager.IMPORTANCE_LOW))
        val abrir = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val parar = PendingIntent.getService(this, 1, Intent(this, Servico::class.java).setAction(PARAR), PendingIntent.FLAG_IMMUTABLE)
        val n = Notification.Builder(this, "overlay").setSmallIcon(R.drawable.aviso).setContentTitle("PokeMMO Helper")
            .setContentText(texto).setContentIntent(abrir).setOngoing(true)
            .addAction(Notification.Action.Builder(null, "Desligar", parar).build()).build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        else startForeground(1, n)
    }

    /** O Android encerra a captura quando a tela é bloqueada ou a pessoa para o compartilhamento. */
    private fun pausar() {
        soltarCaptura()
        pausado = true
        icone.pausado = true
        getSystemService(NotificationManager::class.java)?.let { avisoPausado(it) }
    }

    private fun avisoPausado(nm: NotificationManager) {
        val abrir = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        nm.notify(1, Notification.Builder(this, "overlay").setSmallIcon(R.drawable.aviso).setContentTitle("PokeMMO Helper pausado")
            .setContentText("O Android parou a captura. Toque aqui para continuar.").setContentIntent(abrir).build())
    }

    override fun onDestroy() {
        fim = true
        ligado = false
        getSystemService(DisplayManager::class.java).unregisterDisplayListener(aoMudarTela)
        soltarCaptura()
        for (v in listOf(icone, painel, lixo)) runCatching { wm.removeViewImmediate(v) }
        painel.web.destroy()
        leitura.quitSafely()
        toques.quitSafely()
        super.onDestroy()
    }

    // ---------------------------------------------------------------- captura
    @Suppress("DEPRECATION")
    private fun medir() {
        val m = DisplayMetrics()
        getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).getRealMetrics(m)
        tela = m        // só troca depois de pronta: a leitura roda ao lado
    }

    /**
     * A captura é sempre um quadrado do tamanho do lado maior da tela, e o Android centraliza a tela nele. Assim nada
     * precisa mudar quando o celular gira: trocar o tamanho na hora do giro deixava a imagem cortada no Android 14.
     */
    private fun capturar() {
        val menor = min(tela.widthPixels, tela.heightPixels)
        val maior = max(tela.widthPixels, tela.heightPixels)
        val lado = if (menor > 1260) maior * 1080 / menor else maior    // em telas de altíssima resolução, poupa memória
        val r = ImageReader.newInstance(lado, lado, PixelFormat.RGBA_8888, 2)
        imagens = r
        virtual = projecao!!.createVirtualDisplay("PokeOverlay", lado, lado, tela.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, r.surface, null, null)
        hLeitura.removeCallbacksAndMessages(null)
        hLeitura.post(ciclo)
    }

    private fun soltarCaptura() {
        hLeitura.removeCallbacksAndMessages(null)
        virtual?.release()
        virtual = null
        val r = imagens
        imagens = null
        if (r != null) hLeitura.post { r.close() }      // a thread de leitura pode estar usando a última imagem
        projecao?.let { p -> projecao = null; runCatching { p.stop() } }
    }

    /** Onde o painel aparece na captura. */
    private fun coberto() = if (!aberto) Rect()
        else Rect(lpPainel.x, lpPainel.y, lpPainel.x + lpPainel.width, lpPainel.y + lpPainel.height)

    private var memoria = ByteArray(0)
    private var passo = 0
    @Volatile private var girou = false
    private val ciclo = object : Runnable {
        override fun run() {
            val t = System.nanoTime()
            try {
                val n = nucleo
                val im = if (n != null) imagens?.acquireLatestImage() else null
                if (im != null) {
                    val p = im.planes[0]
                    passo = p.rowStride
                    val tam = passo * im.height
                    if (memoria.size != tam) memoria = ByteArray(tam)
                    p.buffer.get(memoria, 0, min(tam, p.buffer.remaining()))
                    im.close()
                }
                // Com a tela parada não chega imagem nova; se ela girou, relê a última com as medidas certas.
                if (n != null && passo > 0 && (im != null || girou)) {
                    girou = false
                    val d = tela
                    val batalha = n.quadro(memoria, passo, d.widthPixels, d.heightPixels, coberto())
                    ui.post { icone.batalha = batalha }
                }
            } catch (e: Throwable) {
                Log.e("PokeOverlay", "leitura", e)
            }
            if (fim || imagens == null) return
            val gasto = (System.nanoTime() - t) / 1_000_000
            // Descansa pelo menos o dobro do que trabalhou, para não esquentar o celular nem tirar quadros do jogo.
            hLeitura.postDelayed(this, (gasto * 2).coerceIn(if (aberto) 700L else 1400L, 4000L))
        }
    }

    override fun onConfigurationChanged(c: Configuration) {
        super.onConfigurationChanged(c)
        conferirTela()
    }

    /** No Android 11 o aviso de configuração chega antes de a medida nova da tela valer; o da tela chega depois. */
    private val aoMudarTela = object : DisplayManager.DisplayListener {
        override fun onDisplayAdded(id: Int) {}
        override fun onDisplayRemoved(id: Int) {}
        override fun onDisplayChanged(id: Int) { if (id == Display.DEFAULT_DISPLAY) conferirTela() }
    }

    private fun conferirTela() {
        if (fim) return
        val antes = tela
        medir()
        if (antes == tela) return
        girou = true
        posicionar()
    }

    // ---------------------------------------------------------------- janelas
    private fun lp(w: Int, h: Int) = LayoutParams(w, h, LayoutParams.TYPE_APPLICATION_OVERLAY,
        LayoutParams.FLAG_NOT_FOCUSABLE or LayoutParams.FLAG_NOT_TOUCH_MODAL or LayoutParams.FLAG_LAYOUT_IN_SCREEN or
            LayoutParams.FLAG_LAYOUT_NO_LIMITS or LayoutParams.FLAG_HARDWARE_ACCELERATED, PixelFormat.TRANSLUCENT).apply {
        gravity = Gravity.TOP or Gravity.LEFT
        title = "PokeOverlay"
        if (Build.VERSION.SDK_INT >= 28) layoutInDisplayCutoutMode = LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
    }

    private fun montar() {
        icone = Icone(this)
        lpIcone = lp(dp(52), dp(52))
        painel = Painel(this)
        painel.visibility = View.GONE
        lpPainel = lp(dp(330), dp(320))
        lixo = Lixo(this)
        lixo.visibility = View.GONE
        lpLixo = lp(dp(84), dp(84)).apply { flags = flags or LayoutParams.FLAG_NOT_TOUCHABLE }
        posicionar(false)
        wm.addView(painel, lpPainel)
        wm.addView(lixo, lpLixo)
        wm.addView(icone, lpIcone)
    }

    /** Lugar e tamanho guardados separados para o celular em pé e deitado, em fração da tela. */
    private fun guardado(k: String, padrao: Float) = prefs.getFloat((if (deitado) "d_" else "p_") + k, padrao)
    private fun guardar(k: String, v: Float) = prefs.edit().putFloat((if (deitado) "d_" else "p_") + k, v).apply()

    private fun posicionar(aplicar: Boolean = true) {
        val W = tela.widthPixels
        val H = tela.heightPixels
        lpIcone.width = dp(52); lpIcone.height = dp(52)
        lpIcone.x = (guardado("ix", if (deitado) .012f else .02f) * W).toInt().coerceIn(0, W - lpIcone.width)
        lpIcone.y = (guardado("iy", if (deitado) .42f else .30f) * H).toInt().coerceIn(0, H - lpIcone.height)
        val margem = dp(8)
        val maxW = W - 2 * margem
        val maxH = H - 2 * margem
        // Deitado, o painel ocupa menos da metade da largura; em pé, quase toda ela e menos da metade da altura.
        val padraoW = if (deitado) min(dp(350), (W * .46f).toInt()) else min(dp(420), maxW)
        val padraoH = if (deitado) min(dp(440), (H * .66f).toInt()) else min(dp(480), (H * .46f).toInt())
        lpPainel.width = guardado("w", 0f).let { if (it > 0) (it * W).toInt() else padraoW }.coerceIn(min(dp(290), maxW), maxW)
        lpPainel.height = guardado("h", 0f).let { if (it > 0) (it * H).toInt() else padraoH }.coerceIn(min(dp(230), maxH), maxH)
        lpPainel.x = (guardado("px", if (deitado) .02f else .5f) * W).toInt().let {
            if (!deitado && guardado("px", -1f) < 0) (W - lpPainel.width) / 2 else it }
        lpPainel.y = (guardado("py", if (deitado) .31f else .27f) * H).toInt()
        if (digitando) {        // o teclado cobre a parte de baixo: o painel sobe e encolhe enquanto se digita
            lpPainel.y = if (deitado) 0 else dp(30)
            lpPainel.height = min(lpPainel.height, (H * if (deitado) .5f else .5f).toInt())
        }
        lpPainel.x = lpPainel.x.coerceIn(0, W - lpPainel.width)
        lpPainel.y = lpPainel.y.coerceIn(0, H - lpPainel.height)
        lpLixo.x = (W - lpLixo.width) / 2
        lpLixo.y = H - lpLixo.height - dp(24)
        if (aplicar) {
            wm.updateViewLayout(icone, lpIcone)
            wm.updateViewLayout(painel, lpPainel)
            wm.updateViewLayout(lixo, lpLixo)
        }
    }

    private fun abrir(sim: Boolean) {
        if (pausado && sim) {
            startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            return
        }
        if (!sim) { teclado(false); Ponte().acao("busca", "0") }
        aberto = sim
        painel.visibility = if (sim) View.VISIBLE else View.GONE
        icone.visibility = if (sim) View.GONE else View.VISIBLE
        if (sim) { posicionar(); atualizarPainel() }
    }

    private fun atualizarPainel() {
        hToques.removeCallbacks(redesenho)
        hToques.post(redesenho)
    }

    private val redesenho = Runnable { if (aberto) nucleo?.let { mostrar(it.tela()) } }

    private fun mostrar(json: String) = ui.post { if (!fim) painel.web.evaluateJavascript("mostrar($json)", null) }

    private fun teclado(sim: Boolean) {
        if (sim == digitando) return
        digitando = sim
        lpPainel.flags = if (sim) lpPainel.flags and LayoutParams.FLAG_NOT_FOCUSABLE.inv()
                         else lpPainel.flags or LayoutParams.FLAG_NOT_FOCUSABLE
        posicionar()
        val imm = getSystemService(InputMethodManager::class.java)
        if (sim) {
            painel.web.requestFocus()
            ui.postDelayed({
                painel.web.evaluateJavascript("document.getElementById('campo').focus()", null)
                imm.showSoftInput(painel.web, 0)
            }, 150)
        } else imm.hideSoftInputFromWindow(painel.windowToken, 0)
    }

    inner class Ponte {
        @JavascriptInterface fun acao(nome: String, valor: String) {
            hToques.post {
                try { nucleo?.let { mostrar(it.acao(nome, valor)) } } catch (e: Throwable) { Log.e("PokeOverlay", "toque", e) }
            }
        }
        @JavascriptInterface fun fechar() { ui.post { abrir(false) } }
        @JavascriptInterface fun teclado(sim: Boolean) { ui.post { this@Servico.teclado(sim) } }
    }

    // ---------------------------------------------------------------- peças
    /** Arraste de uma janela inteira, com as posições da tela e não da própria janela, que se move junto. */
    private inner class Arraste(val alvo: () -> LayoutParams, val vista: () -> View, val aoSoltar: (Boolean) -> Unit,
                                val aoMover: (() -> Unit)? = null, val tamanho: Boolean = false) : View.OnTouchListener {
        var ix = 0f; var iy = 0f; var a = 0; var b = 0; var moveu = false
        val folga = ViewConfiguration.get(this@Servico).scaledTouchSlop

        @SuppressLint("ClickableViewAccessibility")
        override fun onTouch(v: View, e: MotionEvent): Boolean {
            val p = alvo()
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    ix = e.rawX; iy = e.rawY; moveu = false
                    a = if (tamanho) p.width else p.x
                    b = if (tamanho) p.height else p.y
                }
                // Ao soltar, vale o lugar em que o dedo saiu, que num gesto rápido fica longe do último movimento.
                MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP -> {
                    val solta = e.actionMasked == MotionEvent.ACTION_UP
                    val dx = (e.rawX - ix).toInt()
                    val dy = (e.rawY - iy).toInt()
                    if (!moveu && hypot(dx.toFloat(), dy.toFloat()) < folga) {
                        if (solta) aoSoltar(false)
                        return true
                    }
                    moveu = true
                    if (tamanho) {
                        p.width = (a + dx).coerceIn(min(dp(290), tela.widthPixels), tela.widthPixels - p.x)
                        p.height = (b + dy).coerceIn(min(dp(230), tela.heightPixels), tela.heightPixels - p.y)
                    } else {
                        p.x = (a + dx).coerceIn(0, max(0, tela.widthPixels - p.width))
                        p.y = (b + dy).coerceIn(0, max(0, tela.heightPixels - p.height))
                    }
                    wm.updateViewLayout(vista(), p)
                    if (solta) aoSoltar(true) else aoMover?.invoke()
                }
                MotionEvent.ACTION_CANCEL -> aoSoltar(moveu)
            }
            return true
        }
    }

    @SuppressLint("ViewConstructor", "ClickableViewAccessibility")
    private inner class Icone(c: Context) : View(c) {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        var batalha = false
            set(v) { if (field != v) { field = v; invalidate() } }
        var pausado = false
            set(v) { field = v; invalidate() }

        init {
            contentDescription = "Abrir o PokeMMO Helper"
            setOnTouchListener(Arraste({ lpIcone }, { this }, { moveu ->
                lixo.visibility = GONE
                when {
                    !moveu -> abrir(true)
                    noLixo() -> stopSelf()
                    else -> {
                        guardar("ix", lpIcone.x / tela.widthPixels.toFloat())
                        guardar("iy", lpIcone.y / tela.heightPixels.toFloat())
                    }
                }
            }, { lixo.visibility = VISIBLE; lixo.aceso = noLixo() }))
        }

        private fun noLixo() = abs(lpIcone.x + lpIcone.width / 2 - lpLixo.x - lpLixo.width / 2) < dp(52) &&
            abs(lpIcone.y + lpIcone.height / 2 - lpLixo.y - lpLixo.height / 2) < dp(52)

        override fun onDraw(k: Canvas) {
            val r = width * .4f
            val cx = width / 2f
            val cy = height / 2f
            alpha = if (batalha || pausado) 1f else .8f
            val q = RectF(cx - r, cy - r, cx + r, cy + r)
            p.style = Paint.Style.FILL
            p.color = 0xEE1F2226.toInt()
            k.drawCircle(cx, cy, r, p)
            p.color = if (batalha) 0xFFE5484D.toInt() else 0xFF5C616A.toInt()
            k.drawArc(q, 180f, 180f, true, p)
            val traco = if (batalha) 0xFFF2F3F5.toInt() else 0xFFA9B0BA.toInt()
            p.style = Paint.Style.STROKE
            p.strokeWidth = r * .12f
            p.color = traco
            k.drawCircle(cx, cy, r, p)
            k.drawLine(cx - r, cy, cx - r * .34f, cy, p)
            k.drawLine(cx + r * .34f, cy, cx + r, cy, p)
            p.style = Paint.Style.FILL
            p.color = if (batalha) traco else 0xFF1F2226.toInt()
            k.drawCircle(cx, cy, r * .32f, p)
            p.style = Paint.Style.STROKE
            p.color = traco
            k.drawCircle(cx, cy, r * .32f, p)
            if (pausado) {
                p.style = Paint.Style.FILL
                p.color = 0xFFF5B84B.toInt()
                k.drawCircle(cx + r * .75f, cy - r * .75f, r * .38f, p)
                p.color = 0xFF1F2226.toInt()
                k.drawRect(cx + r * .60f, cy - r * .93f, cx + r * .71f, cy - r * .57f, p)
                k.drawRect(cx + r * .79f, cy - r * .93f, cx + r * .90f, cy - r * .57f, p)
            }
        }
    }

    /** Onde soltar o ícone para desligar. */
    private inner class Lixo(c: Context) : View(c) {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        var aceso = false
            set(v) { if (field != v) { field = v; invalidate() } }

        override fun onDraw(k: Canvas) {
            val c = width / 2f
            val r = width * if (aceso) .46f else .36f
            p.style = Paint.Style.FILL
            p.color = if (aceso) 0xF0E5484D.toInt() else 0xD01F2226.toInt()
            k.drawCircle(c, c, r, p)
            p.style = Paint.Style.STROKE
            p.strokeWidth = dp(3).toFloat()
            p.strokeCap = Paint.Cap.ROUND
            p.color = Color.WHITE
            val d = width * .12f
            k.drawLine(c - d, c - d, c + d, c + d, p)
            k.drawLine(c + d, c - d, c - d, c + d, p)
        }
    }

    @SuppressLint("ViewConstructor", "SetJavaScriptEnabled", "ClickableViewAccessibility")
    private inner class Painel(c: Context) : FrameLayout(c) {
        val web = object : WebView(c) {
            override fun onCreateInputConnection(a: EditorInfo): InputConnection? =
                super.onCreateInputConnection(a).also {     // deitado, o teclado não pode tomar a tela inteira
                    a.imeOptions = a.imeOptions or EditorInfo.IME_FLAG_NO_EXTRACT_UI or EditorInfo.IME_FLAG_NO_FULLSCREEN
                }
        }

        init {
            background = GradientDrawable().apply {
                setColor(0xFF1F2226.toInt()); cornerRadius = dp(14).toFloat(); setStroke(dp(1), 0xFF4A5059.toInt())
            }
            outlineProvider = object : ViewOutlineProvider() {
                override fun getOutline(v: View, o: Outline) = o.setRoundRect(0, 0, v.width, v.height, dp(14).toFloat())
            }
            clipToOutline = true
            web.settings.apply { javaScriptEnabled = true; textZoom = 100; allowFileAccess = false; allowContentAccess = false }
            web.setBackgroundColor(0xFF1F2226.toInt())
            web.overScrollMode = OVER_SCROLL_NEVER
            web.isVerticalScrollBarEnabled = false
            web.webViewClient = object : WebViewClient() {
                override fun onPageFinished(v: WebView?, u: String?) = atualizarPainel()
            }
            web.addJavascriptInterface(Ponte(), "App")
            val html = assets.open("painel.html").bufferedReader().readText()
            web.loadDataWithBaseURL("https://painel.invalid/", html, "text/html", "utf-8", null)
            val b = dp(1)
            addView(web, LayoutParams(-1, -1).apply { setMargins(b, dp(24), b, b) })
            val solto = { _: Boolean ->
                if (!digitando) {
                    guardar("px", lpPainel.x / tela.widthPixels.toFloat()); guardar("py", lpPainel.y / tela.heightPixels.toFloat())
                    guardar("w", lpPainel.width / tela.widthPixels.toFloat()); guardar("h", lpPainel.height / tela.heightPixels.toFloat())
                }
            }
            addView(Alca(c, false).apply { setOnTouchListener(Arraste({ lpPainel }, { this@Painel }, solto)) }, LayoutParams(-1, dp(24)))
            addView(Alca(c, true).apply { setOnTouchListener(Arraste({ lpPainel }, { this@Painel }, solto, null, true)) },
                LayoutParams(dp(38), dp(38), Gravity.BOTTOM or Gravity.RIGHT))
        }

        override fun dispatchKeyEvent(e: KeyEvent): Boolean {
            if (e.keyCode == KeyEvent.KEYCODE_BACK && digitando) {
                if (e.action == KeyEvent.ACTION_UP) { Ponte().acao("busca", "0"); teclado(false) }
                return true
            }
            return super.dispatchKeyEvent(e)
        }
    }

    /** Faixa de arrastar (em cima) ou canto de redimensionar (embaixo). */
    private inner class Alca(c: Context, val canto: Boolean) : View(c) {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = 0x99FFFFFF.toInt(); strokeCap = Paint.Cap.ROUND; strokeWidth = dp(if (canto) 2 else 4).toFloat()
        }

        init { contentDescription = if (canto) "Mudar o tamanho" else "Mover o painel" }

        override fun onDraw(k: Canvas) {
            val w = width.toFloat()
            val h = height.toFloat()
            if (canto) for (d in intArrayOf(8, 15)) k.drawLine(w - dp(6) - dp(d), h - dp(7), w - dp(7), h - dp(6) - dp(d), p)
            else k.drawLine(w / 2 - dp(20), h / 2, w / 2 + dp(20), h / 2, p)
        }
    }
}
