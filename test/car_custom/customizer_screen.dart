import 'package:flutter/material.dart';
import 'package:flutter_scene/scene.dart' as fscene;
import 'package:vector_math/vector_math.dart' as vm;

class CarCustomizerScreen extends StatefulWidget {
  const CarCustomizerScreen({
    super.key,
    this.assetPath = 'assets/models/car.glb',
  });

  final String assetPath;

  @override
  State<CarCustomizerScreen> createState() => _CarCustomizerScreenState();
}

class _CarCustomizerScreenState extends State<CarCustomizerScreen> {
  late fscene.Scene _scene;
  bool _isLoaded = false;
  String? _errorMessage;
  late fscene.Node _car;

  @override
  void initState() {
    super.initState();
    _initScene();
  }

  Future<void> _initScene() async {
    try {
      _scene = fscene.Scene();
      
      // Load car model
      _car = await fscene.Node.fromGlbAsset(widget.assetPath);
      _scene.add(_car);

      if (mounted) {
        setState(() {
          _isLoaded = true;
        });
      }
    } catch (e, st) {
      debugPrint('Failed to load 3D scene: $e\n$st');
      if (mounted) {
        setState(() {
          _errorMessage = e.toString();
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF121212),
      body: SafeArea(
        child: _buildContent(),
      ),
    );
  }

  Widget _buildContent() {
    if (_errorMessage != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.error_outline, color: Colors.amber, size: 48),
              const SizedBox(height: 16),
              const Text(
                'Failed to load 3D Model',
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 18,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                _errorMessage!,
                textAlign: TextAlign.center,
                style: const TextStyle(color: Colors.white70, fontSize: 13),
              ),
              const SizedBox(height: 20),
              ElevatedButton.icon(
                onPressed: () {
                  setState(() {
                    _errorMessage = null;
                    _isLoaded = false;
                  });
                  _initScene();
                },
                icon: const Icon(Icons.refresh),
                label: const Text('Retry'),
              ),
            ],
          ),
        ),
      );
    }

    if (!_isLoaded) {
      return const Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            CircularProgressIndicator(color: Colors.amber),
            SizedBox(height: 16),
            Text(
              'Loading 3D Car Model...',
              style: TextStyle(color: Colors.white70),
            ),
          ],
        ),
      );
    }

    return fscene.SceneView(
      _scene,
      cameraBuilder: (elapsed) => fscene.PerspectiveCamera(
        position: vm.Vector3(3.0, 1.5, 3.0),
        target: vm.Vector3(0.0, 0.5, 0.0),
      ),
    );
  }
}