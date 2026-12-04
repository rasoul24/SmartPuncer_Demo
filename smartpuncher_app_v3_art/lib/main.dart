import 'dart:async';
import 'dart:ui' show FontFeature;

import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

void main() => runApp(const SmartPuncherApp());

// ============================================================
// PALETTE
// ============================================================

const paper = Color(0xFFF1E7D0);
const paperLight = Color(0xFFF8F1E3);
const ink = Color.fromARGB(255, 9, 8, 7);
const red = Color.fromARGB(255, 135, 18, 5);
const muted = Color.fromARGB(255, 107, 87, 56);
const line = Color.fromARGB(255, 14, 9, 1);

// ============================================================
// APPLICATION
// ============================================================

class SmartPuncherApp extends StatelessWidget {
  const SmartPuncherApp({super.key});

  ThemeData _buildBrushTheme() {
    final base = ThemeData(
      useMaterial3: true,
      scaffoldBackgroundColor: paper,
      colorScheme: ColorScheme.fromSeed(
        seedColor: red,
        primary: red,
        surface: paperLight,
      ),
    );

    final brushText = GoogleFonts.caveatBrushTextTheme(base.textTheme);

    return base.copyWith(
      textTheme: brushText,
      primaryTextTheme:
          GoogleFonts.caveatBrushTextTheme(base.primaryTextTheme),
      appBarTheme: AppBarTheme(
        backgroundColor: paper,
        foregroundColor: ink,
        titleTextStyle: GoogleFonts.caveatBrush(
          fontSize: 27,
          fontWeight: FontWeight.w700,
          color: ink,
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          textStyle: GoogleFonts.caveatBrush(
            fontSize: 19,
            fontWeight: FontWeight.w700,
            letterSpacing: .5,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(4),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          textStyle: GoogleFonts.caveatBrush(
            fontSize: 18,
            fontWeight: FontWeight.w700,
          ),
          side: const BorderSide(color: ink, width: 1.2),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'SmartPuncher',
      debugShowCheckedModeBanner: false,
      theme: _buildBrushTheme(),
      home: const Shell(),
    );
  }
}

// ============================================================
// NAVIGATION ET TRANSITIONS
// ============================================================

class Shell extends StatefulWidget {
  const Shell({super.key});

  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell>
    with SingleTickerProviderStateMixin {
  int tab = 0;
  int direction = 1;

  late final PageController _pageController;
  late final AnimationController _brushController;

  @override
  void initState() {
    super.initState();

    _pageController = PageController(initialPage: 0);

    _brushController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 520),
    );
  }

  void changeTab(int newTab) {
    if (newTab == tab) return;

    direction = newTab > tab ? 1 : -1;

    setState(() {
      tab = newTab;
    });

    // Lance le coup de pinceau.
    _brushController.forward(from: 0);

    // Fait glisser la page vers la nouvelle section.
    _pageController.animateToPage(
      newTab,
      duration: const Duration(milliseconds: 520),
      curve: Curves.easeInOutCubic,
    );
  }

  @override
  void dispose() {
    _pageController.dispose();
    _brushController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      const Home(),
      Training(onSaved: () {}),
      const Devices(),
      const Stats(),
      const Profile(),
    ];

    return Scaffold(
      body: SafeArea(
        child: Stack(
          children: [
            // Pages de l'application.
            PageView(
              controller: _pageController,
              physics: const NeverScrollableScrollPhysics(),
              onPageChanged: (index) {
                if (tab != index) {
                  setState(() => tab = index);
                }
              },
              children: [
                for (int i = 0; i < pages.length; i++)
                  KeepAlivePage(
                    key: ValueKey('page_$i'),
                    child: pages[i],
                  ),
              ],
            ),

            // Animation du coup de pinceau au-dessus des pages.
            Positioned.fill(
              child: IgnorePointer(
                child: AnimatedBuilder(
                  animation: _brushController,
                  builder: (context, child) {
                    final progress = _brushController.value;

                    if (progress <= 0 || progress >= 1) {
                      return const SizedBox.shrink();
                    }

                    return CustomPaint(
                      painter: BrushTransitionPainter(
                        progress: progress,
                        direction: direction,
                      ),
                    );
                  },
                ),
              ),
            ),
          ],
        ),
      ),

      // Barre de navigation.
      bottomNavigationBar: NavigationBar(
        height: 70,
        backgroundColor: paperLight,
        indicatorColor: red.withValues(alpha: .14),
        selectedIndex: tab,
        onDestinationSelected: changeTab,
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            label: 'Camp',
          ),
          NavigationDestination(
            icon: Icon(Icons.timer_outlined),
            label: 'Rounds',
          ),
          NavigationDestination(
            icon: Icon(Icons.sports_mma_outlined),
            label: 'Gear',
          ),
          NavigationDestination(
            icon: Icon(Icons.bar_chart_outlined),
            label: 'Stats',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            label: 'Profil',
          ),
        ],
      ),
    );
  }
}

// Permet de conserver l'état des pages lorsqu'on change d'onglet.
class KeepAlivePage extends StatefulWidget {
  final Widget child;

  const KeepAlivePage({
    super.key,
    required this.child,
  });

  @override
  State<KeepAlivePage> createState() => _KeepAlivePageState();
}

class _KeepAlivePageState extends State<KeepAlivePage>
    with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return widget.child;
  }
}

// ============================================================
// PEINTRE : TRANSITION ROUGE
// ============================================================

class BrushTransitionPainter extends CustomPainter {
  final double progress;
  final int direction;

  BrushTransitionPainter({
    required this.progress,
    required this.direction,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;

    // Le pinceau traverse l'écran dans le sens de navigation.
    final travel = direction * (w * (0.8 - progress * 1.6));

    // Apparition et disparition progressives.
    final opacity = Curves.easeInOut.transform(
      (1 - (progress - 0.5).abs() * 2).clamp(0.0, 1.0),
    );

    canvas.save();

    canvas.translate(travel, 0);

    // Inversion horizontale si on revient vers la gauche.
    if (direction < 0) {
      canvas.translate(w, 0);
      canvas.scale(-1, 1);
    }

    // Trajectoire diagonale du pinceau.
    final stroke = Path()
      ..moveTo(-w * .20, h * .88)
      ..cubicTo(
        w * .18,
        h * .78,
        w * .48,
        h * .43,
        w * 1.18,
        h * .10,
      );

    // Halo diffus autour du trait.
    final glow = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 100
      ..strokeCap = StrokeCap.round
      ..color = red.withValues(alpha: .20 * opacity)
      ..maskFilter = const MaskFilter.blur(
        BlurStyle.normal,
        28,
      );

    canvas.drawPath(stroke, glow);

    // Corps principal du pinceau avec dégradé.
    final body = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 43
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..shader = LinearGradient(
        colors: [
          Color(0x00C92318).withValues(alpha: opacity),
          const Color(0xFFE52D1E).withValues(alpha: opacity),
          const Color(0xFF9D1009).withValues(alpha: opacity),
          Color(0x00C92318).withValues(alpha: opacity),
        ],
      ).createShader(Rect.fromLTWH(0, 0, w, h));

    canvas.drawPath(stroke, body);

    // Traits secs et irréguliers du pinceau.
    final dryPaint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeWidth = 5
      ..color = const Color(0xFFFF8064).withValues(
        alpha: .75 * opacity,
      );

    for (int i = 0; i < 5; i++) {
      final offset = i * 7.0;

      final dryStroke = Path()
        ..moveTo(w * .04, h * (.84 - offset / h))
        ..quadraticBezierTo(
          w * .43,
          h * .57 - offset,
          w * .98,
          h * .20 - offset / 2,
        );

      canvas.drawPath(dryStroke, dryPaint);
    }

    // Projections d'encre autour de la trajectoire.
    final splatterPaint = Paint()
      ..color = red.withValues(alpha: .65 * opacity);

    final splatters = [
      Offset(w * .12, h * .80),
      Offset(w * .20, h * .75),
      Offset(w * .35, h * .64),
      Offset(w * .52, h * .48),
      Offset(w * .70, h * .34),
      Offset(w * .88, h * .22),
    ];

    for (int i = 0; i < splatters.length; i++) {
      canvas.drawCircle(
        splatters[i],
        (i.isEven ? 5.0 : 2.5) * opacity,
        splatterPaint,
      );
    }

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant BrushTransitionPainter oldDelegate) {
    return oldDelegate.progress != progress ||
        oldDelegate.direction != direction;
  }
}

// ============================================================
// COMPOSANTS GRAPHIQUES
// ============================================================

class Stamp extends StatelessWidget {
  final String text;
  final Color color;

  const Stamp(
    this.text, {
    super.key,
    this.color = red,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: 9,
        vertical: 5,
      ),
      decoration: BoxDecoration(
        border: Border.all(
          color: color,
          width: 2,
        ),
        borderRadius: BorderRadius.circular(3),
      ),
      child: Text(
        text,
        style: TextStyle(
          color: color,
          fontSize: 9,
          fontWeight: FontWeight.w900,
          letterSpacing: 1.3,
        ),
      ),
    );
  }
}

class PixelGlove extends StatelessWidget {
  const PixelGlove({super.key});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 44,
      height: 44,
      child: CustomPaint(
        painter: GlovePainter(),
      ),
    );
  }
}

class GlovePainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()..color = red;

    const cells = [
      [0, 1],
      [1, 0],
      [2, 0],
      [3, 1],
      [0, 2],
      [1, 2],
      [2, 2],
      [3, 2],
      [1, 3],
      [2, 3],
      [1, 4],
      [2, 4],
    ];

    for (final cell in cells) {
      canvas.drawRect(
        Rect.fromLTWH(
          cell[0] * 8.0 + 4,
          cell[1] * 8.0 + 2,
          7,
          7,
        ),
        paint,
      );
    }

    canvas.drawRect(
      const Rect.fromLTWH(12, 34, 16, 5),
      Paint()..color = ink,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

class Label extends StatelessWidget {
  final String text;

  const Label(this.text, {super.key});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Text(
          text.toUpperCase(),
          style: const TextStyle(
            fontSize: 10,
            fontWeight: FontWeight.w900,
            letterSpacing: 1.7,
          ),
        ),
        const SizedBox(width: 9),
        const Expanded(
          child: Divider(color: line),
        ),
      ],
    );
  }
}

class Sheet extends StatelessWidget {
  final Widget child;

  const Sheet({
    super.key,
    required this.child,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: paperLight,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(7),
        boxShadow: const [
          BoxShadow(
            color: Color(0x16000000),
            offset: Offset(3, 4),
            blurRadius: 0,
          ),
        ],
      ),
      child: child,
    );
  }
}

class Score extends StatelessWidget {
  final String big;
  final String small;
  final String top;

  const Score(
    this.big,
    this.small,
    this.top, {
    super.key,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(11),
      decoration: BoxDecoration(
        color: paperLight,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            top,
            style: const TextStyle(
              color: red,
              fontSize: 11,
              fontWeight: FontWeight.w900,
              letterSpacing: .5,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            big,
            style: const TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w900,
            ),
          ),
          Text(
            small,
            style: const TextStyle(
              color: muted,
              fontSize: 9,
              fontWeight: FontWeight.bold,
            ),
          ),
        ],
      ),
    );
  }
}

// ============================================================
// PAGE 1 : CAMP / ACCUEIL
// ============================================================

class Home extends StatelessWidget {
  const Home({super.key});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(19, 15, 19, 24),
      children: [
        Row(
          children: [
            const PixelGlove(),
            const SizedBox(width: 8),
            const Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'SMARTPUNCHER',
                    style: TextStyle(
                      fontSize: 21,
                      fontWeight: FontWeight.w900,
                      letterSpacing: .4,
                      height: .95,
                    ),
                  ),
                  Text(
                    'THE IRON FIST',
                    style: TextStyle(
                      fontSize: 18,
                      color: red,
                      letterSpacing: .4,
                    ),
                  ),
                ],
              ),
            ),
            const Stamp('EST. 2026'),
          ],
        ),
        const SizedBox(height: 25),
        const Text(
          'THE DAILY',
          style: TextStyle(
            color: red,
            fontSize: 17,
            fontWeight: FontWeight.w900,
            letterSpacing: 1.2,
          ),
        ),
        const Text(
          'FIGHTER.',
          style: TextStyle(
            fontSize: 58,
            height: .92,
            fontWeight: FontWeight.w900,
            letterSpacing: -1.2,
          ),
        ),
        const Text(
          'Chaque round forge le suivant.',
          style: TextStyle(
            color: muted,
            fontSize: 20,
          ),
        ),
        const SizedBox(height: 20),
        Container(
          padding: const EdgeInsets.all(19),
          decoration: BoxDecoration(
            color: ink,
            borderRadius: BorderRadius.circular(7),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Stamp('NEXT SESSION', color: paper),
              const SizedBox(height: 20),
              const Text(
                'BOXE LIBRE',
                style: TextStyle(
                  color: paper,
                  fontSize: 25,
                  fontWeight: FontWeight.w900,
                  letterSpacing: 1,
                ),
              ),
              const SizedBox(height: 5),
              const Text(
                '03 ROUNDS / 03:00 / REST 01:00',
                style: TextStyle(
                  color: Color(0xFFD4C8B2),
                  fontSize: 15,
                  fontWeight: FontWeight.bold,
                  letterSpacing: 1,
                ),
              ),
              const SizedBox(height: 18),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: FilledButton.icon(
                  onPressed: () {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text(
                          'Ouvre Rounds pour configurer ta séance.',
                        ),
                      ),
                    );
                  },
                  style: FilledButton.styleFrom(
                    backgroundColor: red,
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
                  icon: const Icon(Icons.play_arrow),
                  label: const Text(
                    'PREPARE TO FIGHT',
                    style: TextStyle(
                      fontWeight: FontWeight.w900,
                      letterSpacing: 1,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 24),
        const Label('Fight record'),
        const SizedBox(height: 11),
        const Row(
          children: [
            Expanded(
              child: Score('—', 'PUNCHES', 'TOTAL'),
            ),
            SizedBox(width: 8),
            Expanded(
              child: Score('—', 'MINUTES', 'IN THE GYM'),
            ),
            SizedBox(width: 8),
            Expanded(
              child: Score('—', 'ROUNDS', 'COMPLETED'),
            ),
          ],
        ),
        const SizedBox(height: 18),
        const Sheet(
          child: Row(
            children: [
              Icon(Icons.sports_mma, color: red),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Ton carnet se remplira après tes premiers entraînements.',
                  style: TextStyle(
                    fontSize: 11,
                    color: muted,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        const Center(
          child: Text(
            'TRAIN HARD • STAY HUMBLE • REPEAT',
            style: TextStyle(
              color: muted,
              fontSize: 9,
              letterSpacing: 1.2,
            ),
          ),
        ),
      ],
    );
  }
}

// ============================================================
// PAGE 2 : ROUNDS / ENTRAÎNEMENT
// ============================================================

enum Phase {
  warmup,
  round,
  rest,
  cooldown,
  done,
}

class Training extends StatefulWidget {
  final VoidCallback onSaved;

  const Training({
    super.key,
    required this.onSaved,
  });

  @override
  State<Training> createState() => _TrainingState();
}

class _TrainingState extends State<Training> {
  int rounds = 3;
  int roundSec = 120;
  int restSec = 60;
  int warm = 0;
  int cool = 0;

  int left = 0;
  int right = 0;
  int total = 0;
  int remain = 0;
  int roundNo = 1;

  Phase phase = Phase.done;

  Timer? timer;
  bool running = false;
  bool started = false;

  String fmt(int n) {
    return '${(n ~/ 60).toString().padLeft(2, '0')}:'
        '${(n % 60).toString().padLeft(2, '0')}';
  }

  String get phaseText {
    return switch (phase) {
      Phase.warmup => 'WARM UP',
      Phase.round => 'ROUND $roundNo',
      Phase.rest => 'REST TIME',
      Phase.cooldown => 'COOL DOWN',
      Phase.done => 'SESSION COMPLETE',
    };
  }

  void reset() {
    phase = Phase.done;
    running = false;
    started = false;
  }

  void start() {
    timer?.cancel();

    setState(() {
      total = 0;
      left = 0;
      right = 0;
      roundNo = 1;
      started = true;
      running = true;

      phase = warm > 0 ? Phase.warmup : Phase.round;
      remain = warm > 0 ? warm : roundSec;
    });

    timer = Timer.periodic(
      const Duration(seconds: 1),
      (_) => tick(),
    );
  }

  void tick() {
    if (!mounted || !running) return;

    if (remain > 1) {
      setState(() => remain--);
      return;
    }

    setState(() {
      switch (phase) {
        case Phase.warmup:
          phase = Phase.round;
          remain = roundSec;
          break;

        case Phase.round:
          if (roundNo < rounds && restSec > 0) {
            phase = Phase.rest;
            remain = restSec;
          } else if (roundNo < rounds) {
            roundNo++;
            remain = roundSec;
          } else if (cool > 0) {
            phase = Phase.cooldown;
            remain = cool;
          } else {
            finish();
          }
          break;

        case Phase.rest:
          roundNo++;
          phase = Phase.round;
          remain = roundSec;
          break;

        case Phase.cooldown:
          finish();
          break;

        case Phase.done:
          finish();
          break;
      }
    });
  }

  void finish() {
    timer?.cancel();
    phase = Phase.done;
    running = false;
    started = false;
    widget.onSaved();
  }

  void punch(bool isLeft) {
    setState(() {
      total++;

      if (isLeft) {
        left++;
      } else {
        right++;
      }
    });
  }

  void config() {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, modalSetState) {
            return Container(
              padding: EdgeInsets.fromLTRB(
                20,
                18,
                20,
                MediaQuery.of(ctx).viewInsets.bottom + 20,
              ),
              decoration: const BoxDecoration(
                color: paperLight,
                borderRadius: BorderRadius.vertical(
                  top: Radius.circular(16),
                ),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Stamp('FIGHT PLAN'),
                  const SizedBox(height: 10),
                  const Text(
                    'Build your session',
                    style: TextStyle(
                      fontSize: 23,
                      fontWeight: FontWeight.w900,
                    ),
                  ),
                  _step(
                    'Rounds',
                    rounds,
                    1,
                    12,
                    (v) => modalSetState(() => rounds = v),
                  ),
                  _step(
                    'Round duration (min)',
                    roundSec ~/ 60,
                    1,
                    5,
                    (v) => modalSetState(() => roundSec = v * 60),
                  ),
                  _step(
                    'Rest (30 sec units)',
                    restSec ~/ 30,
                    0,
                    4,
                    (v) => modalSetState(() => restSec = v * 30),
                  ),
                  _step(
                    'Warm up (30 sec units)',
                    warm ~/ 30,
                    0,
                    10,
                    (v) => modalSetState(() => warm = v * 30),
                  ),
                  _step(
                    'Cool down (30 sec units)',
                    cool ~/ 30,
                    0,
                    10,
                    (v) => modalSetState(() => cool = v * 30),
                  ),
                  const SizedBox(height: 10),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: () {
                        timer?.cancel();
                        setState(reset);
                        Navigator.pop(ctx);
                      },
                      child: const Text('SAVE FIGHT PLAN'),
                    ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  Widget _step(
    String label,
    int value,
    int min,
    int max,
    ValueChanged<int> onChanged,
  ) {
    return Row(
      children: [
        Expanded(
          child: Text(
            label,
            style: const TextStyle(
              fontWeight: FontWeight.bold,
            ),
          ),
        ),
        IconButton(
          onPressed: value > min
              ? () => onChanged(value - 1)
              : null,
          icon: const Icon(Icons.remove_circle_outline),
        ),
        Text(
          '$value',
          style: const TextStyle(
            fontWeight: FontWeight.w900,
          ),
        ),
        IconButton(
          onPressed: value < max
              ? () => onChanged(value + 1)
              : null,
          icon: const Icon(Icons.add_circle_outline),
        ),
      ],
    );
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(19, 16, 19, 24),
      children: [
        const Stamp('TRAINING MODE'),
        const SizedBox(height: 10),
        const Text(
          'THE FIGHT',
          style: TextStyle(
            fontSize: 34,
            fontWeight: FontWeight.w900,
          ),
        ),
        const Text(
          'Ton ring. Tes règles. Ton rythme.',
          style: TextStyle(
            color: muted,
            fontStyle: FontStyle.italic,
          ),
        ),
        const SizedBox(height: 18),

        if (!started && phase == Phase.done) ...[
          Sheet(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'CURRENT FIGHT PLAN',
                  style: TextStyle(
                    color: red,
                    fontSize: 9,
                    fontWeight: FontWeight.w900,
                    letterSpacing: 1.3,
                  ),
                ),
                const SizedBox(height: 9),
                Text(
                  '$rounds ROUNDS',
                  style: const TextStyle(
                    fontSize: 25,
                    fontWeight: FontWeight.w900,
                  ),
                ),
                Text(
                  '${roundSec ~/ 60}:00 FIGHT / ${restSec}s REST',
                  style: const TextStyle(
                    color: muted,
                    fontSize: 10,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    OutlinedButton.icon(
                      onPressed: config,
                      icon: const Icon(Icons.tune),
                      label: const Text('EDIT PLAN'),
                    ),
                    const Spacer(),
                    const Stamp('READY'),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          SizedBox(
            height: 50,
            child: FilledButton.icon(
              onPressed: start,
              icon: const Icon(Icons.play_arrow),
              label: const Text(
                'START SESSION',
                style: TextStyle(
                  fontWeight: FontWeight.w900,
                  letterSpacing: 1,
                ),
              ),
            ),
          ),
          const SizedBox(height: 18),
          const Label('Session preview'),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: Score('$rounds', 'ROUNDS', 'PLAN'),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Score(fmt(roundSec), 'FIGHT', 'EACH ROUND'),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Score('${restSec}s', 'REST', 'BETWEEN'),
              ),
            ],
          ),
        ] else ...[
          Container(
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(
              color: ink,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Column(
              children: [
                Row(
                  children: [
                    const Stamp('LIVE ROUND', color: paper),
                    const Spacer(),
                    Text(
                      'ROUND $roundNo / $rounds',
                      style: const TextStyle(
                        color: paper,
                        fontWeight: FontWeight.w900,
                        fontSize: 10,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 22),
                Text(
                  phaseText,
                  style: const TextStyle(
                    color: Color(0xFFE6B9A7),
                    fontWeight: FontWeight.w900,
                    letterSpacing: 2,
                    fontSize: 11,
                  ),
                ),
                Text(
                  fmt(remain),
                  style: const TextStyle(
                    color: paper,
                    fontSize: 62,
                    fontWeight: FontWeight.w900,
                    fontFeatures: [FontFeature.tabularFigures()],
                  ),
                ),
                LinearProgressIndicator(
                  value: phase == Phase.round
                      ? 1 - remain / roundSec
                      : 0,
                  color: red,
                  backgroundColor: Colors.white24,
                  minHeight: 7,
                ),
                const SizedBox(height: 10),
                const Text(
                  'KEEP YOUR GUARD UP',
                  style: TextStyle(
                    color: Color(0xFFBEB09A),
                    fontSize: 9,
                    letterSpacing: 2,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 13),
          Row(
            children: [
              Expanded(
                child: Score('$total', 'PUNCHES', 'TOTAL'),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Score('$left', 'LEFT', 'LEAD HAND'),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Score('$right', 'RIGHT', 'REAR HAND'),
              ),
            ],
          ),
          const SizedBox(height: 15),
          const Label('Manual punch simulator'),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: running ? () => punch(true) : null,
                  child: const Text('+ LEFT'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton(
                  onPressed: running ? () => punch(false) : null,
                  child: const Text('+ RIGHT'),
                ),
              ),
            ],
          ),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () {
                    setState(() {
                      running = !running;
                    });
                  },
                  icon: Icon(
                    running ? Icons.pause : Icons.play_arrow,
                  ),
                  label: Text(running ? 'PAUSE' : 'RESUME'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextButton.icon(
                  onPressed: () {
                    timer?.cancel();
                    setState(reset);
                  },
                  icon: const Icon(Icons.stop),
                  label: const Text('END SESSION'),
                ),
              ),
            ],
          ),
        ],
      ],
    );
  }
}

// ============================================================
// PAGE 3 : GEAR / APPAREILS
// ============================================================

class Devices extends StatelessWidget {
  const Devices({super.key});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Stamp('SMART GEAR'),
        const SizedBox(height: 12),
        const Text(
          'YOUR CORNER',
          style: TextStyle(
            fontSize: 30,
            fontWeight: FontWeight.w900,
          ),
        ),
        const SizedBox(height: 16),
        for (final side in ['LEFT GLOVE', 'RIGHT GLOVE'])
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Sheet(
              child: Row(
                children: [
                  const Icon(Icons.sports_mma, color: red),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          side,
                          style: const TextStyle(
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                        const Text(
                          'NOT CONNECTED',
                          style: TextStyle(
                            color: muted,
                            fontSize: 9,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const Stamp('OFFLINE', color: muted),
                ],
              ),
            ),
          ),
        const Text(
          'Le Bluetooth sera intégré dans une prochaine version. '
          'Aucun capteur n’est lu pour le moment.',
          style: TextStyle(
            color: muted,
            fontSize: 12,
          ),
        ),
      ],
    );
  }
}

// ============================================================
// PAGE 4 : STATS
// ============================================================

class Stats extends StatelessWidget {
  const Stats({super.key});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Stamp('FIGHT RECORD'),
        const SizedBox(height: 12),
        const Text(
          'THE NUMBERS',
          style: TextStyle(
            fontSize: 30,
            fontWeight: FontWeight.w900,
          ),
        ),
        const SizedBox(height: 16),
        const Sheet(
          child: Text(
            'Tes statistiques apparaîtront ici après tes premières séances.',
            style: TextStyle(color: muted),
          ),
        ),
      ],
    );
  }
}

// ============================================================
// PAGE 5 : PROFIL
// ============================================================

class Profile extends StatelessWidget {
  const Profile({super.key});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Stamp('FIGHTER CARD'),
        const SizedBox(height: 12),
        const Text(
          'YOUR PROFILE',
          style: TextStyle(
            fontSize: 30,
            fontWeight: FontWeight.w900,
          ),
        ),
        const SizedBox(height: 16),
        const Sheet(
          child: Column(
            children: [
              ListTile(
                leading: Icon(Icons.person_outline),
                title: Text('Profil sportif'),
                subtitle: Text('Configuration à venir'),
              ),
              Divider(color: line),
              ListTile(
                leading: Icon(Icons.notifications_none),
                title: Text('Sons et notifications'),
                subtitle: Text('Configuration à venir'),
              ),
              Divider(color: line),
              ListTile(
                leading: Icon(Icons.info_outline),
                title: Text('SmartPuncher V3'),
                subtitle: Text('Retro Fight Club prototype'),
              ),
            ],
          ),
        ),
      ],
    );
  }
}