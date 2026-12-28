import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:ride_swg/core/theme/app_theme.dart';
import 'package:ride_swg/features/capture/data/photo_source.dart';

/// Records or picks one walk-around video.
class VideoCapturePanel extends StatefulWidget {
  const VideoCapturePanel({super.key, required this.video, required this.onChanged, required this.source, this.steps = carSteps});

  final CaptureVideo? video;
  final ValueChanged<CaptureVideo?> onChanged;
  final PhotoSource source;
  final List<String> steps;

  static const carSteps = [
    'Stand in front of the car, far enough to see all of it.',
    'Hold your phone up high, tilted down a little.',
    'Walk once around the car, slowly. Take about 25 seconds.',
  ];

  @override
  State<VideoCapturePanel> createState() => _VideoCapturePanelState();
}

class _VideoCapturePanelState extends State<VideoCapturePanel> {
  @override
  void initState() {
    super.initState();
    widget.source.recoverLostVideo().then(_use);
  }

  void _use(CaptureVideo? video) {
    if (!mounted || video == null) return;
    if (video.tooBig) {
      return _say('That video is ${video.size}. The limit is ${CaptureVideo.maxMegabytes} MB. '
          'Film a shorter one, or in 1080p.');
    }
    widget.onChanged(video);
  }

  void _say(String text) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _pick(Future<CaptureVideo?> Function() pick) async {
    try {
      _use(await pick());
    } on PlatformException catch (e) {
      if (!mounted) return;
      _say(e.code.contains('denied')
          ? 'RideSwg needs access to your camera or videos. Turn it on in your phone settings.'
          : 'That video could not be opened. Try another one.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final video = widget.video;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final (i, step) in widget.steps.indexed)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Text('${i + 1}. $step', style: AppTextStyles.bodyMedium),
          ),
        const SizedBox(height: 8),
        if (video != null)
          ListTile(
            contentPadding: const EdgeInsets.only(left: 12),
            tileColor: AppColors.surfaceElevated,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            leading: const Icon(Icons.check_circle, color: AppColors.success),
            title: Text('Video ready', style: AppTextStyles.bodyLarge),
            subtitle: Text(video.size, style: AppTextStyles.bodySmall),
            trailing: IconButton(
              tooltip: 'Remove video',
              icon: const Icon(Icons.close),
              onPressed: () => widget.onChanged(null),
            ),
          )
        else
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () => _pick(widget.source.recordVideo),
                  icon: const Icon(Icons.videocam),
                  label: const Text('Record'),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () => _pick(widget.source.galleryVideo),
                  icon: const Icon(Icons.video_library),
                  label: const Text('Choose video'),
                ),
              ),
            ],
          ),
      ],
    );
  }
}
