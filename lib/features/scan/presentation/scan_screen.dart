import 'dart:async';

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
import 'package:ride_swg/features/garage/data/car_model.dart';
import 'package:ride_swg/features/garage/data/garage_provider.dart';
import 'package:ride_swg/features/scan/data/scan_api.dart';
import 'package:ride_swg/features/scan/presentation/scan_viewer.dart';

/// A video or a few photos in, 3D model out. For a whole car, or for one part.
class ScanScreen extends ConsumerStatefulWidget {
  const ScanScreen({super.key, this.api, this.photoSource});

  final ScanApi? api;
  final PhotoSource? photoSource;

  @override
  ConsumerState<ScanScreen> createState() => _ScanScreenState();
}

class _ScanScreenState extends ConsumerState<ScanScreen> {
  late final ScanApi _api = widget.api ?? ScanApi();
  final _form = GlobalKey<FormState>();
  final _make = TextEditingController(), _model = TextEditingController();
  final _year = TextEditingController(), _length = TextEditingController();

  ScanKind _kind = ScanKind.car;
  late final PhotoSource _source = widget.photoSource ?? DevicePhotoSource();
  bool _filming = true;
  CaptureVideo? _video;
  double? _uploaded;
  List<CapturePhoto> _photos = [];
  Scan? _scan;
  String? _error;
  bool _busy = false;
  StreamSubscription<Scan>? _following;

  static const _partSteps = [
    'Put the part on the ground, away from other things.',
    'Hold your phone up high, tilted down a little.',
    'Walk once around it, slowly. Take about 25 seconds.',
  ];

  // Placing a part on a car
  CarModel? _target;
  PartSpot _spot = PartSpot.rear;
  double _turn = 0, _raise = 0, _forward = 0;
  Scan? _fitted;

  bool get _done => _scan?.status == ScanStatus.done;

  /// A car's rough shape is known, so four sides are enough for a rough model.
  /// A part can be any shape, so it needs a video.
  bool get _useVideo => _filming || _kind == ScanKind.part;
  bool get _enough =>
      _useVideo ? _video != null : {for (final p in _photos) if (p.slot != null) p.slot!.angle}.length >= 4;

  @override
  void dispose() {
    _following?.cancel();
    for (final c in [_make, _model, _year, _length]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _start() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final typed = double.tryParse(_length.text.replaceAll(',', '.'));
      // Cars are asked for in metres, parts in centimetres.
      final lengthM = typed == null ? null : (_kind == ScanKind.car ? typed : typed / 100);
      final car = _kind == ScanKind.part
          ? null
          : CarIdentity(_make.text.trim(), _model.text.trim(), int.tryParse(_year.text));
      final scan = _useVideo
          ? await _api.startVideo(_video!, _kind, lengthM: lengthM, car: car, onProgress: (done) {
              // Whole percents only, so the screen is not redrawn for every packet.
              if (mounted && (done * 100).floor() != ((_uploaded ?? -1) * 100).floor()) setState(() => _uploaded = done);
            })
          : await _api.start(_photos, _kind, lengthM: lengthM, car: car);
      if (!mounted) return;
      setState(() {
        _scan = scan;
        _uploaded = null;
      });
      _following = _api.follow(scan.id).listen(
            (s) => setState(() {
              _scan = s;
              if (s.status == ScanStatus.failed) _stop(s.error);
              if (s.status == ScanStatus.done) _busy = false;
            }),
            onError: (Object e) => setState(() => _stop('$e')),
          );
    } on ServiceException catch (e) {
      if (mounted) setState(() => _stop(e.message));
    }
  }

  void _stop(String? why) {
    _busy = false;
    _uploaded = null;
    _scan = null;
    _error = why ?? 'The scan did not work. Try again.';
  }

  Future<void> _fit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final made = await _api.addPart(Scan.idFrom(_target!.modelUrl)!, _scan!.id, _spot,
          turnDeg: _turn, raiseCm: _raise, forwardCm: _forward);
      if (mounted) setState(() => _fitted = made);
    } on ServiceException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _save() async {
    final target = _target, fitted = _fitted;
    await ref.read(garageProvider.notifier).addCar(
          target != null && fitted != null
              ? target.copyWith(modelUrl: fitted.modelUrl)
              : CarModel(
                  id: 'custom_${DateTime.now().millisecondsSinceEpoch}',
                  name: _model.text.trim(),
                  brand: _make.text.trim(),
                  year: int.tryParse(_year.text) ?? DateTime.now().year,
                  category: 'Sports',
                  modelUrl: _scan!.modelUrl!,
                  thumbnailUrl: 'https://images.unsplash.com/photo-1503736334956-4c8f8e92946d?w=400',
                  colorHex: _scan!.paint ?? '#B0BEC5',
                  isCustomUpload: true,
                ),
        );
    if (mounted) context.pop();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: AppColors.background,
        appBar: AppBar(
          backgroundColor: AppColors.background,
          title: Text(_done ? 'Your scan' : 'Scan in 3D', style: AppTextStyles.headlineSmall),
        ),
        body: SafeArea(
          child: _done
              ? _result()
              : _scan != null || _uploaded != null
                  ? _progress()
                  : _setup(),
        ),
      );

  Widget _setup() => Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            SegmentedButton<ScanKind>(
              segments: const [
                ButtonSegment(value: ScanKind.car, label: Text('Whole car'), icon: Icon(Icons.directions_car)),
                ButtonSegment(value: ScanKind.part, label: Text('One part'), icon: Icon(Icons.build)),
              ],
              selected: {_kind},
              onSelectionChanged: (s) => setState(() => _kind = s.first),
            ),
            const SizedBox(height: 16),
            if (_kind == ScanKind.car) ...[
              _field(_make, 'Make', 'BMW'),
              _field(_model, 'Model', 'X7'),
              _field(_year, 'Year', '2024', whole: true),
              _field(_length, 'Length in metres, if you know it', '4.5', needed: false),
            ] else
              _field(_length, 'Longest side in centimetres', '120'),
            if (_kind == ScanKind.car) ...[
              SegmentedButton<bool>(
                segments: const [
                  ButtonSegment(value: true, label: Text('Video (best)'), icon: Icon(Icons.videocam)),
                  ButtonSegment(value: false, label: Text('4 photos (rough)'), icon: Icon(Icons.photo_camera)),
                ],
                selected: {_filming},
                onSelectionChanged: (s) => setState(() => _filming = s.first),
              ),
              const SizedBox(height: 16),
            ],
            if (_useVideo)
              VideoCapturePanel(
                video: _video,
                onChanged: (v) => setState(() => _video = v),
                source: _source,
                steps: _kind == ScanKind.car ? VideoCapturePanel.carSteps : _partSteps,
              )
            else ...[
              Text('Take the front, left, rear and right of the car, straight on. Stand far enough to see all of it.', style: AppTextStyles.bodyMedium),
              const SizedBox(height: 16),
              PhotoCapturePanel(
                photos: _photos,
                onChanged: (p) => setState(() => _photos = p),
                source: _source,
                slots: const [CaptureSlot.front, CaptureSlot.left, CaptureSlot.rear, CaptureSlot.right],
                showExtras: false,
              ),
            ],
            const SizedBox(height: 16),
            _errorText(),
            _button('Build 3D model', _busy || !_enough ? null : _start),
            if (_kind == ScanKind.car)
              TextButton(
                onPressed: _busy ? null : () => context.pushReplacement('/garage/upload-car'),
                child: const Text('Add a car without scanning'),
              ),
          ],
        ),
      );

  Widget _field(TextEditingController c, String label, String hint, {bool needed = true, bool whole = false}) => Padding(
        padding: const EdgeInsets.only(bottom: 14),
        child: TextFormField(
          controller: c,
          style: AppTextStyles.bodyLarge,
          decoration: InputDecoration(labelText: label, hintText: hint),
          keyboardType: c == _length || whole ? TextInputType.numberWithOptions(decimal: !whole) : null,
          inputFormatters: [if (whole) FilteringTextInputFormatter.digitsOnly],
          validator: (v) {
            final text = (v ?? '').trim();
            if (text.isEmpty) return needed ? 'Fill this in' : null;
            if (c == _length) {
              final n = double.tryParse(text.replaceAll(',', '.'));
              final top = _kind == ScanKind.car ? 20 : 2000;
              if (n == null || n < 2 || n > top) return 'Enter a number from 2 to $top';
            }
            return null;
          },
        ),
      );

  Widget _progress() => Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            LinearProgressIndicator(value: _uploaded ?? _scan!.progress, color: AppColors.gold),
            const SizedBox(height: 20),
            Text(_uploaded == null ? _scan!.stageLabel : 'Sending your video', style: AppTextStyles.headlineSmall, textAlign: TextAlign.center),
            const SizedBox(height: 8),
            Text('This takes a minute or two. Keep this screen open.', style: AppTextStyles.bodyMedium, textAlign: TextAlign.center),
          ],
        ),
      );

  Widget _result() {
    final shown = _fitted ?? _scan!;
    // Parts can only go on scanned cars: other models have no scan behind them.
    final cars = ref.watch(garageProvider).where((c) => Scan.idFrom(c.modelUrl) != null).toList();
    return Column(
      children: [
        SizedBox(
          height: 300,
          child: ScanViewer(
            url: _api.client.resolve(shown.modelUrl!),
            label: 'Your scan',
            paintHex: _fitted == null ? null : _target!.colorHex,
          ),
        ),
        Expanded(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              if (_kind == ScanKind.car)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Text(
                    _scan!.correctedCar != null
                        ? 'Size and proportions corrected to a real ${_scan!.correctedCar}.'
                        : 'Size and proportions come from your pictures alone.',
                    style: AppTextStyles.bodyMedium,
                  ),
                ),
              for (final w in _scan!.warnings)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Text(w, style: AppTextStyles.bodyMedium.copyWith(color: AppColors.gold)),
                ),
              _errorText(),
              if (_kind == ScanKind.car)
                _button('Add to garage', _save)
              else if (cars.isEmpty)
                Text('Scan a car first. Then you can put scanned parts on it.', style: AppTextStyles.bodyLarge)
              else ...[
                DropdownButtonFormField<CarModel>(
                  initialValue: _target,
                  decoration: const InputDecoration(labelText: 'Put it on'),
                  items: [for (final c in cars) DropdownMenuItem(value: c, child: Text(c.fullName))],
                  onChanged: (c) => setState(() {
                    _target = c;
                    _fitted = null;
                  }),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 6,
                  children: [
                    for (final s in PartSpot.values)
                      ChoiceChip(label: Text(s.label), selected: _spot == s, onSelected: (_) => setState(() => _spot = s)),
                  ],
                ),
                _slider('Turn', _turn, 180, '°', (v) => _turn = v),
                _slider('Up or down', _raise, 50, ' cm', (v) => _raise = v),
                _slider('Forward or back', _forward, 100, ' cm', (v) => _forward = v),
                _button(_fitted == null ? 'Try it on' : 'Update', _busy || _target == null ? null : _fit),
                const SizedBox(height: 10),
                if (_fitted != null) _button('Keep it on this car', _busy ? null : _save),
              ],
            ],
          ),
        ),
      ],
    );
  }

  Widget _slider(String label, double value, double reach, String unit, ValueChanged<double> set) => Row(
        children: [
          SizedBox(width: 130, child: Text('$label: ${value.round()}$unit', style: AppTextStyles.bodySmall)),
          Expanded(child: Slider(value: value, min: -reach, max: reach, onChanged: (v) => setState(() => set(v)))),
        ],
      );

  Widget _errorText() => _error == null
      ? const SizedBox.shrink()
      : Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Text(_error!, style: AppTextStyles.bodyMedium.copyWith(color: AppColors.primaryLight)),
        );

  Widget _button(String label, VoidCallback? onPressed) => SizedBox(
        width: double.infinity,
        child: ElevatedButton(
          onPressed: onPressed,
          child: _busy ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2)) : Text(label),
        ),
      );
}
