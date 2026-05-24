import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class ApiService {
  final String baseUrl;
  final _storage = const FlutterSecureStorage();

  ApiService({required this.baseUrl});

  // Save authentication tokens
  Future<void> saveTokens({required String accessToken, required String refreshToken}) async {
    await _storage.write(key: 'access_token', value: accessToken);
    await _storage.write(key: 'refresh_token', value: refreshToken);
  }

  // Get current access token
  Future<String?> getAccessToken() async {
    return await _storage.read(key: 'access_token');
  }

  // Clear session on logout
  Future<void> logout() async {
    await _storage.delete(key: 'access_token');
    await _storage.delete(key: 'refresh_token');
  }

  // HTTP Helper GET request
  Future<http.Response> get(String endpoint) async {
    final token = await getAccessToken();
    final response = await http.get(
      Uri.parse('$baseUrl$endpoint'),
      headers: {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      },
    );
    return response;
  }

  // HTTP Helper POST request
  Future<http.Response> post(String endpoint, Map<String, dynamic> body) async {
    final token = await getAccessToken();
    final response = await http.post(
      Uri.parse('$baseUrl$endpoint'),
      headers: {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      },
      body: jsonEncode(body),
    );
    return response;
  }

  // Securely request dynamic game session tokens
  Future<String?> startNewGameSession(String gameSlug) async {
    try {
      final response = await post('/games/start-session', {'game_slug': gameSlug});
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        return data['cryptographic_token'];
      }
    } catch (e) {
      // Handle network errors
    }
    return null;
  }

  // Securely submit verified game score along with telemetry coordinates
  Future<Map<String, dynamic>> submitGameScore({
    required String gameSlug,
    required String sessionToken,
    required int score,
    required Map<String, dynamic> tapTelemetry,
  }) async {
    try {
      final response = await post('/games/submit-score', {
        'game_slug': gameSlug,
        'session_token': sessionToken,
        'score': score,
        'telemetry': tapTelemetry,
      });
      if (response.statusCode == 200) {
        return jsonDecode(response.body);
      }
    } catch (e) {
      // Handle connection exceptions
    }
    return {'status': 'error', 'coins_earned': 0};
  }

  // Request withdrawal (Paytm / UPI)
  Future<Map<String, dynamic>> requestPayout(String upiId, double amount) async {
    try {
      final response = await post('/withdraw/request', {
        'upi_id': upiId,
        'amount_in_rupees': amount,
      });
      return {
        'statusCode': response.statusCode,
        'body': jsonDecode(response.body),
      };
    } catch (e) {
      return {'statusCode': 500, 'body': {'detail': 'Connection timed out'}};
    }
  }
}
