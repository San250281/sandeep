import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:applovin_max/applovin_max.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_analytics/firebase_analytics.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  
  // 1. Initialize Firebase (Staging fallback configuration)
  try {
    await Firebase.initializeApp();
    debugPrint("Firebase Initialized.");
  } catch (e) {
    debugPrint("Firebase Init bypassed for local debug: $e");
  }

  // 2. Initialize AppLovin MAX SDK
  try {
    Map? sdkConfiguration = await AppLovinMAX.initialize("YOUR_APPLOVIN_SDK_KEY_HERE");
    debugPrint("AppLovin MAX Initialized successfully: $sdkConfiguration");
  } catch (e) {
    debugPrint("Ad Mediation Init bypassed for local debug: $e");
  }

  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => AppStateProvider()),
      ],
      child: const RewardGamingApp(),
    ),
  );
}

class AppStateProvider extends ChangeNotifier {
  String _locale = 'en'; // Default English
  int _balanceCoins = 0;
  bool _isLoggedIn = false;

  String get locale => _locale;
  int get balanceCoins => _balanceCoins;
  bool get isLoggedIn => _isLoggedIn;

  void toggleLanguage() {
    _locale = _locale == 'en' ? 'hi' : 'en';
    notifyListeners();
  }

  void updateCoins(int amount) {
    _balanceCoins = amount;
    notifyListeners();
  }

  void login(int initialCoins) {
    _isLoggedIn = true;
    _balanceCoins = initialCoins;
    notifyListeners();
  }

  void logout() {
    _isLoggedIn = false;
    _balanceCoins = 0;
    notifyListeners();
  }
}

class RewardGamingApp extends StatelessWidget {
  const RewardGamingApp({super.key});

  @override
  Widget build(BuildContext context) {
    final state = Provider.of<AppStateProvider>(context);
    
    return MaterialApp(
      title: 'Reward Gaming Hub',
      theme: ThemeData(
        brightness: Brightness.dark,
        primaryColor: Colors.deepPurple,
        scaffoldBackgroundColor: const Color(0xFF0F0B1E),
        colorScheme: const ColorScheme.dark(
          primary: Colors.deepPurpleAccent,
          secondary: Colors.amber,
          background: Color(0xFF0F0B1E),
        ),
        useMaterial3: true,
      ),
      home: state.isLoggedIn ? const MainDashboardScreen() : const LoginScreen(),
    );
  }
}

// -------------------------------------------------------------
// UI SCREEN STUBS
// -------------------------------------------------------------

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _phoneController = TextEditingController();
  final _otpController = TextEditingController();
  bool _otpSent = false;

  @override
  Widget build(BuildContext context) {
    final state = Provider.of<AppStateProvider>(context, listen: false);
    final isHindi = state.locale == 'hi';

    return Scaffold(
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                isHindi ? "इनाम गेमिंग हब" : "REWARD GAMING HUB",
                style: const TextStyle(fontSize: 32, fontWeight: FontWeight.bold, color: Colors.amber),
              ),
              const SizedBox(height: 40),
              if (!_otpSent) ...[
                TextField(
                  controller: _phoneController,
                  keyboardType: TextInputType.phone,
                  decoration: InputDecoration(
                    labelText: isHindi ? "फ़ोन नंबर दर्ज करें (+91)" : "Enter Phone Number (+91)",
                    border: const OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 20),
                ElevatedButton(
                  onPressed: () {
                    setState(() {
                      _otpSent = true;
                    });
                  },
                  child: Text(isHindi ? "ओटीपी प्राप्त करें" : "Request OTP"),
                ),
              ] else ...[
                TextField(
                  controller: _otpController,
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(
                    labelText: isHindi ? "6-अंकों का ओटीपी" : "6-Digit OTP",
                    border: const OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 20),
                ElevatedButton(
                  onPressed: () {
                    // Mock verify
                    state.login(100);
                  },
                  child: Text(isHindi ? "लॉगिन करें" : "Verify & Login"),
                ),
              ],
              const SizedBox(height: 20),
              TextButton(
                onPressed: state.toggleLanguage,
                child: Text(isHindi ? "Switch to English" : "हिंदी में बदलें"),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class MainDashboardScreen extends StatelessWidget {
  const MainDashboardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final state = Provider.of<AppStateProvider>(context);
    final isHindi = state.locale == 'hi';

    return Scaffold(
      appBar: AppBar(
        title: Text(isHindi ? "मेरा डैशबोर्ड" : "Game Arena"),
        actions: [
          IconButton(
            icon: const Icon(Icons.logout),
            onPressed: () => state.logout(),
          )
        ],
      ),
      body: SingleChildScrollView(
        child: Padding(
          padding: const EdgeInsets.all(16.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Wallet Card
              Card(
                color: Colors.deepPurple.shade900,
                child: Padding(
                  padding: const EdgeInsets.all(20.0),
                  child: Column(
                    children: [
                      Text(isHindi ? "सिक्का शेष" : "Wallet Balance", style: const TextStyle(fontSize: 16)),
                      const SizedBox(height: 10),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          const Icon(Icons.monetization_on, color: Colors.amber, size: 36),
                          const SizedBox(width: 8),
                          Text("${state.balanceCoins} Coins", style: const TextStyle(fontSize: 32, fontWeight: FontWeight.bold)),
                        ],
                      ),
                      Text("= ₹${state.balanceCoins / 100.0} INR", style: const TextStyle(color: Colors.white70)),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 24),
              // Play Games Header
              Text(isHindi ? "रोमांचक खेल खेलें" : "Play Casual Mini-Games", style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
              const SizedBox(height: 12),
              // Spin Wheel Stub
              ListTile(
                leading: const Icon(Icons.toys, color: Colors.tealAccent),
                title: Text(isHindi ? "स्पिन व्हील" : "Lucky Spin Wheel"),
                subtitle: Text(isHindi ? "हर घंटे स्पिन करें और जीतें" : "Spin and win daily rewards"),
                trailing: const Icon(Icons.play_circle_fill),
                onTap: () {
                  // Simulate game session start and score submit
                  state.updateCoins(state.balanceCoins + 25);
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text("+25 Coins credited!")),
                  );
                },
              ),
              const Divider(),
              // Quiz Game Stub
              ListTile(
                leading: const Icon(Icons.quiz, color: Colors.orangeAccent),
                title: Text(isHindi ? "ज्ञान प्रश्नोत्तरी" : "Trivia GK Quiz"),
                subtitle: Text(isHindi ? "सामान्य ज्ञान के प्रश्नों के उत्तर दें" : "Answer GK questions and earn coins"),
                trailing: const Icon(Icons.play_circle_fill),
                onTap: () {
                  state.updateCoins(state.balanceCoins + 15);
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text("+15 Coins credited!")),
                  );
                },
              ),
              const SizedBox(height: 24),
              // Watch Rewarded Ads Header
              Text(isHindi ? "वीडियो विज्ञापन देखें" : "Earn Double - Rewarded Videos", style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
              const SizedBox(height: 12),
              ElevatedButton.icon(
                icon: const Icon(Icons.video_call),
                style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.amber,
                  foregroundColor: Colors.black,
                  padding: const EdgeInsets.symmetric(vertical: 16),
                ),
                onPressed: () {
                  // Simulate ad watch
                  state.updateCoins(state.balanceCoins + 100);
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text("Ad viewed! +100 Coins credited.")),
                  );
                },
                label: Text(isHindi ? "वीडियो देखें (जीतें 100 सिक्के)" : "Watch Video (+100 Coins)"),
              )
            ],
          ),
        ),
      ),
    );
  }
}
