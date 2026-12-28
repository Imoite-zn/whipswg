import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:ride_swg/core/service/service_client.dart';
import 'package:ride_swg/core/theme/app_theme.dart';
import 'package:ride_swg/features/capture/data/capture_photo.dart';
import 'package:ride_swg/features/capture/data/photo_source.dart';
import 'package:ride_swg/features/capture/presentation/photo_capture_panel.dart';
import 'package:ride_swg/features/capture/presentation/video_capture_panel.dart';
import 'package:ride_swg/features/catalogue/data/build_controller.dart';
import 'package:ride_swg/features/catalogue/data/build_spec.dart';
import 'package:ride_swg/features/catalogue/data/catalogue_api.dart';
import 'package:ride_swg/features/catalogue/presentation/build_editor.dart';
import 'package:ride_swg/features/garage/data/car_model.dart';
import 'package:ride_swg/features/garage/data/garage_provider.dart';

enum _Step { identity, photos, review }

/// Add a car: say what it is, show it, check the 3D result.
class AddCatalogueCarScreen extends ConsumerStatefulWidget {
  const AddCatalogueCarScreen({super.key, this.api, this.photoSource});

  final CatalogueApi? api;
  final PhotoSource? photoSource;

  @override
  ConsumerState<AddCatalogueCarScreen> createState() => _AddCatalogueCarScreenState();
}

class _AddCatalogueCarScreenState extends ConsumerState<AddCatalogueCarScreen> {
  static const _categories = ['Sports', 'Super Car', 'Muscle', 'Sedan', 'Rally', 'Truck', 'Hatchback', 'SUV'];

  late final CatalogueApi _api = widget.api ?? CatalogueApi();
  final _form = GlobalKey<FormState>();
  final _make = TextEditingController(), _model = TextEditingController(), _year = TextEditingController();
  String _category = _categories.first;

  _Step _step = _Step.identity;
  bool _busy = false;
  String? _error;
  CatalogueMatch? _match;
  late final PhotoSource _source = widget.photoSource ?? DevicePhotoSource();
  bool _filming = false;
  CaptureVideo? _video;
  double? _uploaded;
  List<CapturePhoto> _photos = [];
  List<String> _notes = [];
  BuildController? _build;

  @override
  void dispose() {
    _make.dispose();
    _model.dispose();
    _year.dispose();
    _build?.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() work) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await work();
    } on ServiceException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
          _uploaded = null;
        });
      }
    }
  }

  Future<void> _find() async {
    if (!_form.currentState!.validate()) return;
    await _run(() async {
      final match = await _api.match(
        make: _make.text.trim(),
        model: _model.text.trim(),
        year: int.parse(_year.text),
      );
      if (!mounted) return;
      setState(() {
        _match = match;
        if (match.kind == MatchKind.exact) _step = _Step.photos;
      });
    });
  }

  Future<void> _read() => _run(() async {
        final id = _match!.car!.id;
        final reading = _filming
            ? await _api.readVideo(id, _video!, onProgress: (done) {
                // Whole percents only, so the screen is not redrawn for every packet.
                if (mounted && (done * 100).floor() != ((_uploaded ?? -1) * 100).floor()) setState(() => _uploaded = done);
              })
            : await _api.readPhotos(id, _photos);
        if (mounted) _review(reading.spec, reading.notes);
      });

  void _review(BuildSpec spec, List<String> notes) {
    final old = _build;
    setState(() {
      _notes = notes;
      _build = BuildController(api: _api, carId: _match!.car!.id, spec: spec)
        ..addListener(() => setState(() {}))
        ..start();
      _step = _Step.review;
    });
    old?.dispose();
  }

  Future<void> _save() async {
    final build = _build!, car = _match!.car!, spec = build.spec;
    final url = await build.finish();
    if (url == null || !mounted) return; // the preview shows what went wrong
    await ref.read(garageProvider.notifier).addCar(CarModel(
          id: 'custom_${DateTime.now().millisecondsSinceEpoch}',
          name: _model.text.trim(),
          brand: _make.text.trim(),
          year: int.parse(_year.text),
          category: _category,
          modelUrl: url,
          thumbnailUrl: 'https://images.unsplash.com/photo-1503736334956-4c8f8e92946d?w=400',
          colorHex: spec.paint?.hex ?? '#B0BEC5',
          isCustomUpload: true,
          baseModelId: car.id,
          buildSpec: spec,
        ));
    if (mounted) context.pop();
  }

  void _back() {
    if (_step == _Step.identity) return context.pop();
    setState(() {
      _error = null;
      _step = _Step.values[_step.index - 1];
    });
  }

  @override
  Widget build(BuildContext context) => PopScope(
        canPop: _step == _Step.identity,
        onPopInvokedWithResult: (popped, _) {
          if (!popped) _back();
        },
        child: Scaffold(
          backgroundColor: AppColors.background,
          appBar: AppBar(
            backgroundColor: AppColors.background,
            leading: BackButton(onPressed: _back),
            title: Text(
              switch (_step) {
                _Step.identity => 'What car is it?',
                _Step.photos => 'Show us your car',
                _Step.review => 'Check your car',
              },
              style: AppTextStyles.headlineSmall,
            ),
          ),
          body: SafeArea(
            child: switch (_step) {
              _Step.identity => _identity(),
              _Step.photos => _photoStep(),
              _Step.review => _reviewStep(),
            },
          ),
        ),
      );

  Widget _identity() {
    final match = _match;
    return Form(
      key: _form,
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          _field(_make, 'Make', 'BMW'),
          _field(_model, 'Model', 'X7 M60i'),
          _field(_year, 'Year', '2024', number: true),
          DropdownButtonFormField<String>(
            initialValue: _category,
            decoration: const InputDecoration(labelText: 'Type'),
            items: [for (final c in _categories) DropdownMenuItem(value: c, child: Text(c))],
            onChanged: (v) => _category = v!,
          ),
          const SizedBox(height: 20),
          if (match != null && match.kind == MatchKind.none) ...[
            Text('We do not have a 3D model of this car yet.', style: AppTextStyles.bodyLarge),
            TextButton(
              onPressed: () => context.pushReplacement(Uri(
                path: '/garage/upload-car',
                queryParameters: {'make': _make.text.trim(), 'model': _model.text.trim(), 'year': _year.text},
              ).toString()),
              child: const Text('Add it without a matching 3D model'),
            ),
          ] else if (match != null && match.kind != MatchKind.exact) ...[
            Text('The closest 3D model we have is the ${match.car!.name} (${match.car!.years}).', style: AppTextStyles.bodyLarge),
            TextButton(onPressed: () => setState(() => _step = _Step.photos), child: const Text('Use this one')),
          ],
          _errorText(),
          _mainButton('Find my car', _busy ? null : _find),
        ],
      ),
    );
  }

  Widget _field(TextEditingController c, String label, String hint, {bool number = false}) => Padding(
        padding: const EdgeInsets.only(bottom: 14),
        child: TextFormField(
          controller: c,
          decoration: InputDecoration(labelText: label, hintText: hint),
          style: AppTextStyles.bodyLarge,
          textCapitalization: TextCapitalization.words,
          keyboardType: number ? TextInputType.number : null,
          inputFormatters: number ? [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(4)] : null,
          // An old answer must not be used for a different car.
          onChanged: (_) {
            if (_match != null) setState(() => _match = null);
          },
          validator: (v) {
            final text = v?.trim() ?? '';
            if (text.isEmpty) return 'Enter the ${label.toLowerCase()}';
            if (number && ((int.tryParse(text) ?? 0) < 1900)) return 'Enter a year such as 2024';
            return null;
          },
        ),
      );

  Widget _photoStep() => ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(
            'We found the ${_match!.car!.name}. Show it to us and we will match the paint, rims and add-ons.',
            style: AppTextStyles.bodyMedium,
          ),
          const SizedBox(height: 16),
          SegmentedButton<bool>(
            segments: const [
              ButtonSegment(value: false, label: Text('Photos'), icon: Icon(Icons.photo_camera)),
              ButtonSegment(value: true, label: Text('Video'), icon: Icon(Icons.videocam)),
            ],
            selected: {_filming},
            onSelectionChanged: _busy ? null : (s) => setState(() => _filming = s.first),
          ),
          const SizedBox(height: 16),
          if (_filming)
            VideoCapturePanel(video: _video, onChanged: (v) => setState(() => _video = v), source: _source)
          else ...[
            Text('Two to four photos from different sides work well.', style: AppTextStyles.bodyMedium),
            const SizedBox(height: 16),
            PhotoCapturePanel(
              photos: _photos,
              onChanged: (p) => setState(() => _photos = p),
              slots: const [CaptureSlot.frontLeft, CaptureSlot.left, CaptureSlot.rearRight, CaptureSlot.rear],
              extrasLabel: 'Close-ups of rims or mods',
              source: _source,
            ),
          ],
          const SizedBox(height: 16),
          _errorText(),
          if (_uploaded != null) ...[
            LinearProgressIndicator(value: _uploaded! < 1 ? _uploaded : null, color: AppColors.gold),
            const SizedBox(height: 12),
          ],
          _mainButton(
            _filming ? 'Read my video' : 'Read my photos',
            _busy || (_filming ? _video == null : _photos.isEmpty) ? null : _read,
          ),
          TextButton(
            onPressed: _busy ? null : () => _review(const BuildSpec(), const []),
            child: const Text('Skip photos and choose myself'),
          ),
        ],
      );

  Widget _reviewStep() => Column(
        children: [
          SizedBox(height: 260, child: BuildPreview(controller: _build!, label: _match!.car!.name)),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(20),
              children: [
                for (final n in _notes)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Text(n, style: AppTextStyles.bodyMedium.copyWith(color: AppColors.gold)),
                  ),
                BuildEditor(car: _match!.car!, controller: _build!),
                const SizedBox(height: 20),
                _mainButton('Add to garage', _build!.busy ? null : _save),
                if (_match!.car!.credit.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text('3D model: ${_match!.car!.credit}', style: AppTextStyles.bodySmall),
                  ),
              ],
            ),
          ),
        ],
      );

  Widget _errorText() => _error == null
      ? const SizedBox.shrink()
      : Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Text(_error!, style: AppTextStyles.bodyMedium.copyWith(color: AppColors.primaryLight)),
        );

  Widget _mainButton(String label, VoidCallback? onPressed) => SizedBox(
        width: double.infinity,
        child: ElevatedButton(
          onPressed: onPressed,
          child: _busy ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2)) : Text(label),
        ),
      );
}
