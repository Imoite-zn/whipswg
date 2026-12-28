import 'dart:ui' show Color;

import 'package:ride_swg/features/catalogue/data/build_spec.dart';
import 'package:ride_swg/features/mod_builder/data/mod_options_data.dart';

/// Links the shop's options to what the 3D model can show.
///
/// Body kits, rear diffusers and exhausts have no 3D part yet: they count
/// towards the price and the spec sheet only.
const partModels = {
  'splitter_stock': ('splitter', null),
  'splitter_carbon_stage2': ('splitter', 'splitter_front'),
  'splitter_vrs_street': ('splitter', 'splitter_front'),
  'skirts_stock': ('skirts', null),
  'skirts_carbon_blades': ('skirts', 'skirts_side'),
  'spoiler_none': ('spoiler', null),
  'spoiler_ducktail': ('spoiler', 'spoiler_ducktail'),
  'spoiler_gt_wing': ('spoiler', 'spoiler_gt_wing'),
};

/// The nearest shape we have for each wheel. Null keeps the car's own wheels.
const Map<String, String?> wheelModels = {
  'wheels_stock': null,
  'wheels_te37': 'wheels_6_spoke',
  'wheels_bbs_chr': 'wheels_mesh',
  'wheels_rotiform_aerodisc': 'wheels_disc',
};

BuildSpec withPart(BuildSpec spec, ModularBodyPart part) {
  if (part.slot == 'Hood') return spec.copyWith(carbonHood: part.id == 'hood_vented_carbon');
  final model = partModels[part.id];
  return model == null ? spec : spec.withAddon(model.$1, model.$2);
}

String hexOf(Color c) => '#${(c.toARGB32() & 0xFFFFFF).toRadixString(16).padLeft(6, '0').toUpperCase()}';

Color colourOf(String hex) => Color(0xFF000000 | int.parse(hex.substring(1), radix: 16));

Coat coatFor(PaintColorOption p) => Coat(
      hexOf(p.color),
      switch (p.finish) {
        PaintFinish.gloss => 'gloss',
        PaintFinish.metallic => 'metallic',
        PaintFinish.matte => 'matte',
        // The model has no all-over carbon yet, so show its colour and sheen.
        PaintFinish.satin || PaintFinish.carbonWrap => 'satin',
      },
    );

/// The shop option for the car's present paint, or a free "as it is now" one.
PaintColorOption paintOptionFor(Coat? coat) {
  for (final p in PaintColorOption.curatedColors) {
    if (coat != null && coatFor(p) == coat) return p;
  }
  return PaintColorOption(
    name: 'Current paint',
    color: coat == null ? const Color(0xFFB0BEC5) : colourOf(coat.hex),
    finish: PaintFinish.gloss,
    finishLabel: 'As it is now',
    price: 0,
    laborHours: 0,
    filmType: 'No change',
  );
}

Map<String, ModularBodyPart> partsFor(BuildSpec spec) {
  final out = <String, ModularBodyPart>{};
  for (final part in ModularBodyPart.allParts) {
    final model = partModels[part.id];
    final fits = part.slot == 'Hood'
        ? (part.id == 'hood_vented_carbon') == spec.carbonHood
        : model == null
            ? part.price == 0
            : spec.addons[model.$1] == model.$2;
    if (fits) out.putIfAbsent(part.slot, () => part);
  }
  return out;
}

WheelSetupOption wheelFor(BuildSpec spec) => WheelSetupOption.wheels.firstWhere(
      (w) => wheelModels[w.id] == spec.addons['wheels'],
      orElse: () => WheelSetupOption.wheels.first,
    );
