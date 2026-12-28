import 'package:flutter/material.dart';
import 'package:ride_swg/core/theme/app_theme.dart';
import 'package:ride_swg/features/catalogue/data/build_controller.dart';
import 'package:ride_swg/features/catalogue/data/build_spec.dart';
import 'package:ride_swg/features/catalogue/data/catalogue_api.dart';
import 'package:ride_swg/features/catalogue/presentation/car_viewer.dart';

const _swatches = [
  '#F5F5F0', '#B0BEC5', '#6C7A89', '#0D0D0D', '#D62828', '#FF6F00', '#CFA94E', '#1B4D3E', '#1565C0', '#4A148C',
];

/// The car in 3D, with what to show while it loads or if it fails.
class BuildPreview extends StatelessWidget {
  const BuildPreview({super.key, required this.controller, required this.label, this.orbit = '35deg 78deg 105%'});

  final BuildController controller;
  final String label;
  final String orbit;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: controller,
        builder: (context, _) {
          final url = controller.viewerUrl;
          return Stack(
            alignment: Alignment.center,
            children: [
              if (url != null)
                Positioned.fill(child: CarViewer(url: url, spec: controller.spec, label: label, orbit: orbit)),
              if (controller.busy) const CircularProgressIndicator(color: AppColors.gold),
              if (controller.error != null)
                Container(
                  margin: const EdgeInsets.all(20),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(color: AppColors.surface, borderRadius: BorderRadius.circular(12)),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(controller.error!, style: AppTextStyles.bodyMedium, textAlign: TextAlign.center),
                      TextButton(onPressed: controller.retry, child: const Text('Try again')),
                    ],
                  ),
                ),
            ],
          );
        },
      );
}

/// Picks a colour, and optionally a finish.
class CoatPicker extends StatelessWidget {
  const CoatPicker({super.key, required this.title, required this.coat, required this.onChanged});

  final String title;
  final Coat? coat;
  final ValueChanged<Coat> onChanged;

  @override
  Widget build(BuildContext context) {
    final hex = coat?.hex;
    // The colour read from the photos comes first if it is not one of ours.
    final colours = [if (hex != null && !_swatches.contains(hex)) hex, ..._swatches];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: AppTextStyles.bodyMedium),
        const SizedBox(height: 8),
        SizedBox(
          height: 40,
          child: ListView(
            scrollDirection: Axis.horizontal,
            children: [
              for (final c in colours)
                Semantics(
                  button: true,
                  selected: c == hex,
                  label: '$title $c',
                  child: GestureDetector(
                    onTap: () => onChanged(Coat(c, coat?.finish ?? 'gloss')),
                    child: Container(
                      width: 36,
                      height: 36,
                      margin: const EdgeInsets.only(right: 10),
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: Color(0xFF000000 | int.parse(c.substring(1), radix: 16)),
                        border: Border.all(color: c == hex ? AppColors.gold : AppColors.border, width: c == hex ? 3 : 1),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
        if (coat != null)
          Wrap(
            spacing: 6,
            children: [
              for (final f in Coat.finishes)
                ChoiceChip(label: Text(f), selected: coat!.finish == f, onSelected: (_) => onChanged(Coat(coat!.hex, f))),
            ],
          ),
      ],
    );
  }
}

/// Every setting of a build. Used to check and correct what the photos showed.
class BuildEditor extends StatelessWidget {
  const BuildEditor({super.key, required this.car, required this.controller});

  final CatalogueCar car;
  final BuildController controller;

  static const _titles = {
    'spoiler': 'Spoiler',
    'splitter': 'Front splitter',
    'skirts': 'Side skirts',
    'wheels': 'Wheels',
  };

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: controller,
        builder: (context, _) {
          final spec = controller.spec;
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              CoatPicker(title: 'Paint', coat: spec.paint, onChanged: (c) => controller.update(spec.copyWith(paint: c))),
              const SizedBox(height: 16),
              CoatPicker(title: 'Rims', coat: spec.rims, onChanged: (c) => controller.update(spec.copyWith(rims: c))),
              const SizedBox(height: 16),
              Text('Window tint: ${spec.tint == null ? 'factory' : '${spec.tint}%'}', style: AppTextStyles.bodyMedium),
              Slider(
                value: (spec.tint ?? 15).toDouble(),
                max: 95,
                divisions: 19,
                onChanged: (v) => controller.update(spec.copyWith(tint: v.round())),
              ),
              if (car.carbonHood)
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text('Carbon-fibre bonnet', style: AppTextStyles.bodyMedium),
                  value: spec.carbonHood,
                  onChanged: (v) => controller.update(spec.copyWith(carbonHood: v)),
                ),
              for (final type in _titles.entries)
                if (car.addons.any((a) => a.type == type.key)) ...[
                  const SizedBox(height: 12),
                  Text(type.value, style: AppTextStyles.bodyMedium),
                  Wrap(
                    spacing: 6,
                    children: [
                      ChoiceChip(
                        label: const Text('Factory'),
                        selected: spec.addons[type.key] == null,
                        onSelected: (_) => controller.update(spec.withAddon(type.key, null)),
                      ),
                      for (final a in car.addons.where((a) => a.type == type.key))
                        ChoiceChip(
                          label: Text(a.name),
                          selected: spec.addons[type.key] == a.id,
                          onSelected: (_) => controller.update(spec.withAddon(type.key, a.id)),
                        ),
                    ],
                  ),
                ],
            ],
          );
        },
      );
}
