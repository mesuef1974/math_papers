"""بصمات صور الرسم (PNG) لكل صيغ الرسم المسجلة وصورة ورقة التظليل لـ Word.

قيست البصمات على رأس origin/main (59471de) قبل أي تعديل في الشيفرة لبطاقة «النص العربي في صورة الرسم». لا تتغير بعد
البطاقة: كل صورة قائمة بايتًا ببايت (الرسم بلا `axis_names` كما كان). لكل صيغة: SHA-256 لـ PNG كل رسم (المعطى ثم
خيارات الأربعة ثم رسم الإجابة) للبذور 0 و1 و2 بالمقياسين الكبير والمصغّر، متتابعة.
"""

import hashlib
import random

from apps.papers.domain.answer_grid import answer_grid_png
from apps.papers.domain.generators import REGISTRY
from apps.papers.word.graph_png import render_graph

SEEDS = (0, 1, 2)

PINS = {
    ("g10-s1", "1.1", "coefficient_from_graph"): "535d2b6ce1598f2b7eea114c803561de4ec5580f4c88e2c557f2332aa5c4bce6",  # pragma: allowlist secret
    ("g10-s1", "1.2", "draw_vertex_form"): "7f4fb12930ac0ae1fd6264a9efb17da76e9d3ee04399616ea700b572b7a4ee9c",  # pragma: allowlist secret
    ("g10-s1", "1.2", "graph_of_vertex_form"): "367325ddc0ae5cc1534d1828d32d7574533b2d90598c16a26c29fbf763c7a5d7",  # pragma: allowlist secret
    ("g10-s1", "1.2", "vertex_form_rule_from_graph"): "3566aea7da2a9421d8295e59c4d0e75fa9e83de79aacdc5cc273cb86baedeb4e",  # pragma: allowlist secret
    ("g10-s1", "1.3", "draw_standard_form"): "f78bf60b3b6fe5c84813baf4b350e643903e6e62270ae330659cf6035352260a",  # pragma: allowlist secret
    ("g10-s1", "1.3", "graph_of_standard_form"): "367325ddc0ae5cc1534d1828d32d7574533b2d90598c16a26c29fbf763c7a5d7",  # pragma: allowlist secret
    ("g10-s1", "1.3", "vertex_and_axis_from_graph"): "28ff28d219e7e068b244a1a0f703cdb0807a11d7e166f8b2d8aef8cd1d6fac54",  # pragma: allowlist secret
    ("g10-s1", "2.1", "solutions_read_from_graph"): "60ad0e85146312540cdd4f96595fa04d3bcf9af5cf3af4ac7eacdc527e1cf110",  # pragma: allowlist secret
    ("g10-s1", "2.1", "solve_equation_by_graphing"): "f8683616fcc1edc810f38669777cec4e2e957e5e6e2e252e3692100ec5835efe",  # pragma: allowlist secret
    ("g10-s1", "2.10", "center_and_radius_from_graph"): "eb87471b1aa62b9633e9acf13b92a26778fa5451eb56a788e2d8221a30eb929e",  # pragma: allowlist secret
    ("g10-s1", "2.10", "circle_equation_from_graph"): "eb87471b1aa62b9633e9acf13b92a26778fa5451eb56a788e2d8221a30eb929e",  # pragma: allowlist secret
    ("g10-s1", "2.10", "draw_circle_from_equation"): "c6b62151b517275a0656258978afd5e5649c0c21992b6796184bcad87cc8583c",  # pragma: allowlist secret
    ("g10-s1", "2.10", "graph_of_circle_equation"): "7ca791d874591ba7151dc090038da2e1332ccc46eef6b3e5fe42401bab6aa8f3",  # pragma: allowlist secret
    ("g10-s1", "2.2", "draw_factored_form"): "f8683616fcc1edc810f38669777cec4e2e957e5e6e2e252e3692100ec5835efe",  # pragma: allowlist secret
    ("g10-s1", "2.2", "factored_form_from_graph"): "06aa430081e3e3f4f1cf5ec8751842f5074bb9fe9acb030c6a6d3f78e58a7efe",  # pragma: allowlist secret
    ("g10-s1", "2.5", "graph_after_completing_square"): "b0494a1d24f46e77e8bf0d196750f73a199b4df5566b5c39ebcbec4a2f64c3c5",  # pragma: allowlist secret
    ("g10-s1", "2.6", "discriminant_sign_from_graph"): "215fdd5d7717ec6e513de466db5470420a800b4d49d8279aa6531eca284f492a",  # pragma: allowlist secret
    ("g10-s1", "2.8", "solve_system_by_graphing"): "d534844c3ca6106e96564dd1b3c1defdf5fd09ead0f5e16ce4313d3eb5d9b4b3",  # pragma: allowlist secret
    ("g10-s1", "2.8", "system_solutions_from_graph"): "80e76a6507cd53aa38b1ff4f6c82bd5f4a5d725c2fb9953e863e58b43ceeaaec",  # pragma: allowlist secret
    ("g10-s1", "2.9", "draw_solution_on_number_line"): "0b686dd05c4ef67bde1819d05a956eaa17d3b9dc24d472794bc3557c8d3cc3c5",  # pragma: allowlist secret
    ("g10-s1", "2.9", "inequality_interval_from_number_line"): "b21b2a175bbb11f0e4a053f7d1eb41335ea0af5e0309d3a56f03ecd69432f461",  # pragma: allowlist secret
    ("g10-s1", "2.9", "inequality_read_from_graph"): "60ad0e85146312540cdd4f96595fa04d3bcf9af5cf3af4ac7eacdc527e1cf110",  # pragma: allowlist secret
    ("g10-s1", "2.9", "number_line_of_quadratic_inequality"): "0a151d2f05c23bc0da6e2e931a50e38e48c4523e3e4593698601946ae82aa1e3",  # pragma: allowlist secret
    ("g10-s1", "3.3", "height_from_shadow_figure"): "da858ddd55b42e94fbbf7dc0c98cd795a8aa78c46e215e9cb9ca7f27142f2ec5",  # pragma: allowlist secret
    ("g10-s1", "3.3", "missing_side_from_figure"): "9f0ae3711b1f290fe097e05c9665e728cfdd3b3fbe45dc7bea0d7218f7ddc2d4",  # pragma: allowlist secret
    ("g10-s1", "3.3", "missing_side_in_crossed_triangles"): "5a166cbeac5c44553010236d332cd9e97df7f56e89967f132257bfcaa00d63de",  # pragma: allowlist secret
    ("g10-s1", "3.3", "similarity_criterion_from_figure"): "3595b3198dfb4aecf932399eec0dccc833ce1aec42998bb4a7eccfd06611b26f",  # pragma: allowlist secret
    ("g10-s1", "3.4", "altitude_mean_from_figure"): "1263f0ad91b5db762843bf81d6e2858f76e9894e9dff23a374fdc8360ee9a4d3",  # pragma: allowlist secret
    ("g10-s1", "3.4", "leg_from_projection_figure"): "50b41227c0cd2a0bf269f59de0723789e2561727ed8398244a6be57528e8d911",  # pragma: allowlist secret
    ("g10-s1", "3.4", "similarity_statement_from_figure"): "ba90cfebfaab5f0645ea1610c8b66ffd77161cc9b21646a0ed5fdf504afde44c",  # pragma: allowlist secret
    ("g10-s1", "3.5", "midsegment_from_figure"): "144af3a1d202cc3c9a3e1654cecd2a8ddbb73ec99b954e2e32a2f00dcfca073d",  # pragma: allowlist secret
    ("g10-s1", "3.5", "parallel_find_x_from_figure"): "da0bb26bf7b3ef535a450a1df72be5fe745792f0ecb70e1de1461641820f5885",  # pragma: allowlist secret
    ("g10-s1", "3.5", "segment_from_parallel_figure"): "cc0cff39ef22b4b8b07557648b4df3b7195e3cedc374794ad4d7987204981260",  # pragma: allowlist secret
    ("g10-s1", "3.5", "transversals_from_figure"): "8d3b7e0442aae5eb84dbbfa16b2a077c1e11b010ba8c8d356e1afc20be8efeb4",  # pragma: allowlist secret
    ("g12-sci-s1", "1.1", "limit_from_graph"): "d2ff09ff3b48e6f7c5506d6d1f1401842b586a27ca3d0e6969585ce421befd9e",  # pragma: allowlist secret
    ("g12-sci-s1", "1.4", "discontinuity_type_from_graph"): "7a9f71d5c53785343b71afc21ccfb4f71b9deb07da8cd1b48e92c69ee7e3a16f",  # pragma: allowlist secret
    ("g12-sci-s1", "2.1", "tangent_slope_from_graph"): "2baf7eea358b5ed9ee2f877a919d86acad75492df9ae2d06628e469e63b624f7",  # pragma: allowlist secret
    ("g12-sci-s1", "3.1", "function_from_derivative_graph"): "7864c59e215cfe802fe32ff25f659ca476b4a23a6e26e397f519a288feb843b2",  # pragma: allowlist secret
    ("g12-sci-s1", "3.1", "monotonic_from_derivative_graph"): "58dc117234d8125a27073108a27aacb2931b5cf54163cbac8bdce8792dfe994f",  # pragma: allowlist secret
    ("g12-sci-s1", "3.1", "monotonic_from_piecewise_graph"): "109673f88d923bfe8aa5e9b87a8934eb38d20e5a2778c86f2f4e53f6e6be4c9e",  # pragma: allowlist secret
    ("g12-sci-s1", "3.2", "extrema_from_corner_graph"): "47296d1dd8350128ba7d5d5579a1fc263a1f94270df9e195eff81cd1e54c6304",  # pragma: allowlist secret
    ("g12-sci-s1", "3.2", "extremum_from_derivative_graph"): "88af311f744e6d60a9d799829072959c82f62360be4e77c03cd0f4c0470af324",  # pragma: allowlist secret
    ("g12-sci-s1", "3.3", "concavity_from_derivative_graph"): "08fa5b210aea221243941b2e2c593e73b9155a3e1337bac60587d532b9109094",  # pragma: allowlist secret
    ("g12-sci-s1", "3.4", "shape_interval_from_derivative_graph"): "58dc117234d8125a27073108a27aacb2931b5cf54163cbac8bdce8792dfe994f",  # pragma: allowlist secret
    ("g12-sci-s2", "5.2", "area_below_axis_from_graph"): "2228e98838bd357b2f8f696aaeaae336291894a7170dffd97d956bfe9a9476e8",  # pragma: allowlist secret
    ("g12-sci-s2", "5.2", "area_crossing_axis_from_graph"): "cc21dc193e2639675dea341646486199180c88c9612745f7abf80113918f734c",  # pragma: allowlist secret
    ("g12-sci-s2", "5.2", "area_under_parabola_from_graph"): "af3cb091001a03ffb020fa3721025b42f0ff969053c0714ab73b6ae17b7dd84b",  # pragma: allowlist secret
    ("g12-sci-s2", "5.2", "area_under_two_functions_from_graph"): "2dc3d29b9199b3d5e56be9cb0a8948860881fd6cdf5cbcc57359e28221519855",  # pragma: allowlist secret
    ("g12-sci-s2", "5.2", "semicircle_from_graph"): "159e204b513837f01ff0cba5cec9ffd4999a75a30ff21f63210e596e92300efb",  # pragma: allowlist secret
    ("g12-sci-s2", "5.3", "area_between_separate_curves_from_graph"): "4b1cfbc0c7919fe8fd58adea82b334646b1aa9640230974333fcd2b35b16ec0c",  # pragma: allowlist secret
    ("g12-sci-s2", "5.3", "area_between_switching_curves_from_graph"): "28172c175cb6bae4428175fd56dcac858f249a908e6969f63254c1b7aa761011",  # pragma: allowlist secret
    ("g12-sci-s2", "5.3", "area_by_subtracting_triangle_from_graph"): "c77ee774b47cc2e0fc6df38d08dbcde62dd9ccbbd603133ff1f4924b44999a12",  # pragma: allowlist secret
    ("g12-sci-s2", "5.3", "area_enclosed_by_two_curves_from_graph"): "256447749cafdcd90331f9f5e67caafb9411973651a314f4fe91f4743010e5e0",  # pragma: allowlist secret
    ("g12-sci-s2", "5.3", "composite_area_curve_line_axis_from_graph"): "ed48b80dc0c371a41eae162b9c23002bcfe627adfca7fa76432e6f503c9955d2",  # pragma: allowlist secret
    ("g12-sci-s2", "5.4", "cone_volume_from_graph"): "39c01a5db736df4e6bb989f75245a72aa7c4fb02a2ca9341e624e1408b38aee1",  # pragma: allowlist secret
    ("g12-sci-s2", "5.4", "volume_parabola_between_roots_from_graph"): "0610a1df76f92e5a875ad268ad82b7993b94b920e2dc1d43c717ce60ac730eaf",  # pragma: allowlist secret
    ("g12-sci-s2", "5.4", "volume_under_line_from_graph"): "c84fb2b98f21a2569854c6926448be67969402636d912783c6d99ffd5c3cf3df",  # pragma: allowlist secret
    ("g12-sci-s2", "5.4", "volume_under_root_from_graph"): "8d1d7678484314fb4ea4f92f6a34d054d8c9c1335dc8e2c982a79f20db503314",  # pragma: allowlist secret
    ("g12-sci-s2", "5.5", "net_gain_until_rates_meet_from_graph"): "244d83cd1fe5eedc5b1119d0b1e3dc0ea4b19b66273972014f7ede081cab2a4e",  # pragma: allowlist secret
    ("g12-sci-s2", "5.6", "limited_growth_from_graph"): "3f5c58ce52f43e5a7bc98f8b0a12ac5d46c867c0a2edddc2253643359f403468",  # pragma: allowlist secret
    # الوحدة 7 (قرار المالك 2026-12-07): صيغ جديدة، بصماتها عند إضافتها
    ("g12-sci-s2", "7.2", "complex_point_from_graph"): "209bc2ecf342656ee967e1c12a9f6063983659e70f2f4dd9c8221f2d3d94e0b8",  # pragma: allowlist secret
    ("g12-sci-s2", "7.2", "conjugate_graph_choice"): "644b3a6b3bb4b26b0f8f01334bcc0b82e3f380fc68581c40cbb99de240ea8db0",  # pragma: allowlist secret
    ("g12-sci-s2", "7.2", "modulus_from_graph"): "4321175bf545ea5d28474c06cd19894db71f13ae4f05972f3d137fb102c9a5c6",  # pragma: allowlist secret
    ("g12-sci-s2", "7.2", "parallelogram_sum_from_graph"): "39a63aec1e61d96d8bc23ac3ab23fd7aa1de21b7d18516b708a8fb0265652051",  # pragma: allowlist secret
    ("g12-sci-s2", "7.2", "parallelogram_difference_from_graph"): "9e360915905a0a006335c5f48e2133f0ae13d41260a745bf8dbc7fbd5f180115",  # pragma: allowlist secret
    ("g12-sci-s2", "7.2", "distance_from_graph"): "b224f86a838b532841fa7f61ee6a2ecba74b2e9d6b60c5ffd26723c3ce2be35c",  # pragma: allowlist secret
    ("g12-sci-s2", "7.3", "standard_to_polar_from_graph"): "8546e21d172d9a510ee07613adb52069ffdf1d1711635d88d46ebb20228157c0",  # pragma: allowlist secret
    ("g12-sci-s2", "7.3", "polar_product_from_graph"): "d46d54a25243579fedb62a22396f6f61110b60fee367359625023698c6cd8420",  # pragma: allowlist secret
    ("g12-sci-s2", "7.4", "de_moivre_power_from_graph"): "7711d21c996c39b041036d54f60db57a400babe959ba5fd8088b7959354fa53e",  # pragma: allowlist secret
    ("g12-sci-s2", "7.4", "negative_root_from_circle"): "02c59fba2a366163722035abc7300dd712dd1a0d7c5fecfed821d7aa4024aaad",  # pragma: allowlist secret
    ("g12-sci-s2", "7.4", "unity_roots_graph_choice"): "50146f7095b481e386fb5c766d13de2589593b276faa7c7a2cc6baff824476c5",  # pragma: allowlist secret
    # الوحدة 6 (قرار المالك 2026-12-07): صيغ المتجهات الجديدة، بصماتها عند إضافتها
    ("g12-sci-s2", "6.1", "segment_form_from_graph"): "d58879a0cc0d69bfd3457d92e2ced1024f163ca0426c5eba02d821bf46ef5de3",  # pragma: allowlist secret
    ("g12-sci-s2", "6.1", "equivalent_segment_from_graph"): "5f0c064cd35b56b0d080ac6753c37088d15a05dc60b7e6a016beaeea102a2f4f",  # pragma: allowlist secret
    ("g12-sci-s2", "6.1", "components_from_arrow_with_angle"): "aa3730fd2aa5487fc323f29b31f69d5763feda7c4b17e2a9c64068e6e1e4a186",  # pragma: allowlist secret
    ("g12-sci-s2", "6.1", "velocity_from_heading_graph"): "2285e897c141c7642ef214445d7b8706499352584181c583a865a73cb7f79625",  # pragma: allowlist secret
    ("g12-sci-s2", "6.1", "direction_angle_from_graph"): "0815ab8df98763a09d6b33c7b3c47ce1a7406a93ec1154ca86ff4694b259e071",  # pragma: allowlist secret
    ("g12-sci-s2", "6.2", "linear_combination_from_graph"): "57ba8cf94203445df6106153a37f4d2e4b47945b8b239ebe858e48f0826a256d",  # pragma: allowlist secret
    ("g12-sci-s2", "6.2", "linear_combination_graph_choice"): "2815daea20ea0380f9fe2d74da367582e8a1f7093e703316f7e2a7120c0bc182",  # pragma: allowlist secret
    ("g12-sci-s2", "6.2", "parallelogram_vertex_from_graph"): "1bd0b23b53c37d0d0fc77f809a4fcb737e7b06b39422d1e5dd35ec10f7d33d3b",  # pragma: allowlist secret
    ("g12-sci-s2", "6.2", "boat_resultant_from_graph"): "901171ce05d33a9de2f7a97075be9aef731a7752ad4f17d0ff82b5cb6b699a85",  # pragma: allowlist secret
    ("g12-sci-s2", "6.2", "difference_magnitude_from_graph"): "7964f156b4e7f771d8e4d23d0338264786fa5242b4747022fc59526e63ea0d33",  # pragma: allowlist secret
    ("g12-sci-s2", "6.3", "angle_between_from_graph"): "acd00cf5d66b5f120f8f8eb9903ba4baa487357478887387c1de6589cf37795b",  # pragma: allowlist secret
    ("g12-sci-s2", "8.4", "shaded_standard_area"): "678e580e1c5a5e54b7a2b4a0bec1e5f6b4e57527ab2f60330db84de086f09ef3",  # pragma: allowlist secret
    ("g12-sci-s2", "8.4", "shaded_standard_area_choice"): "2404e27ba7d5df08f4d6461e6f0e8826f0abc31f9e7d80a9e9573b45451908dd",  # pragma: allowlist secret
    ("g12-sci-s2", "8.4", "units_shaded_area"): "626a70b92b5b4057793f28558e4d77a5be6639bc068f2edfe0bb3ca02db44117",  # pragma: allowlist secret
    ("g12-sci-s2", "8.4", "units_shaded_choice"): "2d9956b3e1458fd6261180b0c21431e5515bc0f87dab9b79b38ee9747e19238f",  # pragma: allowlist secret
}  # fmt: skip

# ورقة التظليل لـ Word: عشرة أسئلة بلا مفتاح، وعشرون بمفتاح (الجواب i % 4)
GRID_BLANK = "543aaea2e9460b901282529e8cdfa1b75bf37959e69a060c45184c33b42e7a96"  # pragma: allowlist secret
GRID_KEYED = "5df00de77517a1861e2278befc2cb9eef6f1e3284f7cdf1d4766713b482d6d73"  # pragma: allowlist secret


def _graphs(problem):
    found = [] if problem.graph is None else [problem.graph]
    found.extend(problem.option_graphs)
    if problem.answer_graph is not None:
        found.append(problem.answer_graph)
    return found


def _digest(fn) -> str | None:
    h = hashlib.sha256()
    count = 0
    for seed in SEEDS:
        for graph in _graphs(fn(random.Random(seed))):  # noqa: S311
            for compact in (False, True):
                h.update(render_graph(graph, compact)[0])
                count += 1
    return h.hexdigest() if count else None


def test_every_registered_graph_form_renders_byte_for_byte_as_pinned():
    found = {}
    for (course, lesson), fns in REGISTRY.items():
        for fn in fns:
            if digest := _digest(fn):
                found[course, lesson, fn.__name__] = digest
    assert found == PINS


def test_answer_grid_image_for_word_is_byte_for_byte_as_pinned():
    assert hashlib.sha256(answer_grid_png(list(range(1, 11)))).hexdigest() == GRID_BLANK
    keyed = answer_grid_png(list(range(1, 21)), [i % 4 for i in range(20)])
    assert hashlib.sha256(keyed).hexdigest() == GRID_KEYED
