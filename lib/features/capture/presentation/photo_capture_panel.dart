import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:ride_swg/core/theme/app_theme.dart';
import 'package:ride_swg/features/capture/data/capture_photo.dart';
import 'package:ride_swg/features/capture/data/photo_source.dart';

/// Collects photos: one per guided position, plus any number of extras.
class PhotoCapturePanel extends StatefulWidget {
  const PhotoCapturePanel({
    super.key,
    required this.photos,
    required this.onChanged,
    this.slots = CaptureSlot.values,
    this.extrasLabel = 'Walk-around photos',
    this.maxPhotos = 5,
    this.showExtras = true,
    this.source,
  });

  final List<CapturePhoto> photos;
  final ValueChanged<List<CapturePhoto>> onChanged;
  final List<CaptureSlot> slots;
  final String extrasLabel;
  final int maxPhotos;

  /// Whether photos without a fixed position can be added.
  final bool showExtras;
  final PhotoSource? source;

  @override
  State<PhotoCapturePanel> createState() => _PhotoCapturePanelState();
}

class _PhotoCapturePanelState extends State<PhotoCapturePanel> {
  late final PhotoSource _source = widget.source ?? DevicePhotoSource();

  // Read when a pick finishes, not when it starts: the parent may have
  // rebuilt with new photos while the camera was open.
  List<CapturePhoto> get _photos => widget.photos;
  List<CapturePhoto> get _extras => _photos.where((p) => p.slot == null).toList();

  @override
  void initState() {
    super.initState();
    _source.recoverLost().then(_addExtras);
  }

  void _addExtras(List<Uint8List> found) {
    if (!mounted || found.isEmpty || !widget.showExtras) return;
    final room = math.max(0, widget.maxPhotos - _photos.length);
    if (found.length > room) _say('Only $room more photos fit. The rest were left out.');
    widget.onChanged([..._photos, for (final b in found.take(room)) CapturePhoto(bytes: b)]);
  }

  void _say(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _guard(Future<void> Function() pick) async {
    try {
      await pick();
    } on PlatformException catch (e) {
      if (!mounted) return;
      _say(e.code.contains('denied')
          ? 'RideSwg needs access to your camera or photos. Turn it on in your phone settings.'
          : 'That photo could not be opened. Try another one.');
    }
  }

  Future<void> _fill(CaptureSlot slot, {required bool camera}) => _guard(() async {
        final bytes = camera ? await _source.camera() : await _source.gallery();
        if (bytes == null || !mounted) return;
        if (_photos.where((p) => p.slot != slot).length >= widget.maxPhotos) {
          return _say('That is ${widget.maxPhotos} photos already. Remove one first.');
        }
        widget.onChanged([
          ..._photos.where((p) => p.slot != slot),
          CapturePhoto(bytes: bytes, slot: slot),
        ]);
      });

  void _remove(CapturePhoto photo) =>
      widget.onChanged(_photos.where((p) => !identical(p, photo)).toList());

  void _openSlot(CaptureSlot slot, CapturePhoto? current) {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AppColors.surface,
      builder: (sheet) {
        Widget option(IconData icon, String label, VoidCallback run) => ListTile(
              leading: Icon(icon, color: AppColors.gold),
              title: Text(label, style: AppTextStyles.bodyLarge),
              onTap: () {
                Navigator.pop(sheet);
                run();
              },
            );
        return SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 8),
                child: Text(_hint(slot), style: AppTextStyles.bodyMedium, textAlign: TextAlign.center),
              ),
              option(Icons.photo_camera, 'Take photo', () => _fill(slot, camera: true)),
              option(Icons.photo_library, 'Choose from gallery', () => _fill(slot, camera: false)),
              if (current != null) option(Icons.delete_outline, 'Remove photo', () => _remove(current)),
            ],
          ),
        );
      },
    );
  }

  static String _hint(CaptureSlot slot) => slot.high
      ? '${slot.label}: hold your phone up high and tilt it down. Fit the whole subject in the frame.'
      : '${slot.label}: stand back until the whole subject fits, with some space around it.';

  @override
  Widget build(BuildContext context) {
    final bySlot = {for (final p in _photos) if (p.slot != null) p.slot!: p};
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        GridView.count(
          crossAxisCount: 4,
          shrinkWrap: true,
          padding: EdgeInsets.zero,
          physics: const NeverScrollableScrollPhysics(),
          mainAxisSpacing: 8,
          crossAxisSpacing: 8,
          childAspectRatio: 0.82,
          children: [
            for (final slot in widget.slots)
              _SlotTile(slot: slot, photo: bySlot[slot], onTap: () => _openSlot(slot, bySlot[slot])),
          ],
        ),
        if (widget.showExtras) const SizedBox(height: 16),
        if (widget.showExtras) Row(
          children: [
            Expanded(
              child: Text('${widget.extrasLabel} (${_extras.length})', style: AppTextStyles.bodyMedium),
            ),
            IconButton(
              tooltip: 'Take a photo',
              icon: const Icon(Icons.photo_camera, color: AppColors.gold),
              onPressed: () => _guard(() async {
                final b = await _source.camera();
                if (b != null) _addExtras([b]);
              }),
            ),
            IconButton(
              tooltip: 'Choose from gallery',
              icon: const Icon(Icons.photo_library, color: AppColors.gold),
              onPressed: () => _guard(() async => _addExtras(await _source.galleryMany())),
            ),
          ],
        ),
        if (_extras.isNotEmpty)
          SizedBox(
            height: 72,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: _extras.length,
              separatorBuilder: (_, _) => const SizedBox(width: 8),
              itemBuilder: (_, i) {
                final photo = _extras[i];
                return Stack(
                  children: [
                    ClipRRect(
                      borderRadius: BorderRadius.circular(10),
                      child: Image.memory(photo.bytes, width: 72, height: 72, fit: BoxFit.cover, cacheWidth: 216),
                    ),
                    Positioned(
                      right: 0,
                      top: 0,
                      child: Semantics(
                        button: true,
                        label: 'Remove photo ${i + 1}',
                        child: GestureDetector(
                          behavior: HitTestBehavior.opaque,
                          onTap: () => _remove(photo),
                          child: const Padding(
                            padding: EdgeInsets.fromLTRB(16, 4, 4, 16),
                            child: Icon(Icons.cancel, size: 20, color: Colors.white),
                          ),
                        ),
                      ),
                    ),
                  ],
                );
              },
            ),
          ),
      ],
    );
  }
}

class _SlotTile extends StatelessWidget {
  const _SlotTile({required this.slot, required this.photo, required this.onTap});
  final CaptureSlot slot;
  final CapturePhoto? photo;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final filled = photo != null;
    return Semantics(
      button: true,
      label: '${slot.label}, ${filled ? 'added' : 'empty'}',
      excludeSemantics: true,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Container(
          clipBehavior: Clip.hardEdge,
          decoration: BoxDecoration(
            color: AppColors.surfaceElevated,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: filled ? AppColors.success : AppColors.border),
          ),
          child: Column(
            children: [
              Expanded(
                child: filled
                    ? Image.memory(photo!.bytes, fit: BoxFit.cover, width: double.infinity, cacheWidth: 270)
                    : CustomPaint(painter: _AnglePainter(slot), size: Size.infinite),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 2, vertical: 5),
                child: Text(
                  slot.label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: AppTextStyles.labelSmall.copyWith(
                    fontSize: 10,
                    letterSpacing: 0,
                    color: filled ? AppColors.success : AppColors.textSecondary,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The car from above, nose up, with a dot where the person should stand.
class _AnglePainter extends CustomPainter {
  _AnglePainter(this.slot);
  final CaptureSlot slot;

  @override
  void paint(Canvas canvas, Size size) {
    final c = size.center(Offset.zero);
    final u = size.shortestSide / 2;
    final line = Paint()
      ..color = AppColors.textMuted
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5;
    final body = Rect.fromCenter(center: c, width: u * 0.5, height: u * 1.0);
    canvas.drawRRect(RRect.fromRectAndRadius(body, Radius.circular(u * 0.14)), line);
    final screen = c.dy - u * 0.16; // the windscreen marks the front
    canvas.drawLine(Offset(c.dx - u * 0.18, screen), Offset(c.dx + u * 0.18, screen), line);
    // Seen from above with the nose up, the car's own left is on our left.
    final a = slot.angle * math.pi / 180;
    final dot = c + Offset(-math.sin(a), -math.cos(a)) * u * 0.82;
    canvas.drawCircle(dot, u * 0.12, Paint()..color = slot.high ? AppColors.gold : AppColors.primaryLight);
    if (slot.high) canvas.drawCircle(dot, u * 0.19, line..color = AppColors.gold);
  }

  @override
  bool shouldRepaint(_AnglePainter old) => old.slot != slot;
}
