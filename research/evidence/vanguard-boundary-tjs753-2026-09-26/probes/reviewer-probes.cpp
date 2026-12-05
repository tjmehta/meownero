// Reviewer-only probes; the candidate implementation is included unchanged.
#define main candidate_suite_main
#include "/candidate/vanguard/boundary/boundary_tests.cpp"
#undef main
#include "cryptonote_config.h"

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    unsigned failures = 0, cases = 0;
    const auto record = [&](const std::string &id, bool expected, const std::function<bool()> &call) {
        const auto actual = observe(call);
        const std::string want = expected ? "true" : "false";
        std::cout << id << '\t' << want << '\t' << actual << std::endl;
        ++cases; failures += actual != want;
    };
    // Exercise every allowed size-helper combination before feeding shaped proofs.
    record("allowed_size_grid_128_by_12", true, [&] {
        for (size_t n = 1; n <= 128; ++n)
            for (uint8_t d = 1; d <= 12; ++d) {
                auto m = fcmp_pp::membership_proof_len(n, d);
                auto p = fcmp_pp::fcmp_pp_proof_len(n, d);
                if (m < 64 || p != m + n * (96 + 384) || p > 1000000) return false;
            }
        return true;
    });
    std::ifstream file(std::string(argv[1]) + "/fcmp_pp_verify_inputs_1in.bin", std::ios::binary);
    const std::string blob{std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>()};
    Fixture f{};
    if (!file || !serialization::parse_binary(blob, f) || f.layers != 7 || f.pseudo_outs.size() != 1) return 3;
    fcmp_pp::FcmpMembershipProof membership;
    std::vector<fcmp_pp::FcmpPpSalProof> sal;
    std::vector<FcmpInputCompressed> inputs;
    fcmp_pp::fcmp_pp_parts_from_proof_v1(f.proof, f.pseudo_outs, f.layers, membership, sal, inputs);
    const auto trees = fcmp_pp::curve_trees::curve_trees_v1();
    for (bool member : {false, true}) {
        const std::string kind = member ? "membership." : "full.";
        auto proof = member ? membership : f.proof;
        const auto original = proof;
        auto po = f.pseudo_outs;
        auto ki = f.key_images;
        auto ins = inputs;
        auto message = f.message;
        vanguard::TreeAnchor anchor{f.root, f.layers};
        size_t claim = f.layers;
        const auto guarded = [&] {
            return member ? vanguard::verify_membership(proof, claim, anchor, ins)
                : vanguard::verify(message, proof, claim, anchor, po, ki);
        };
        record(kind + "valid_before", true, guarded);
        proof.clear(); record(kind + "empty_proof", false, guarded);
        proof = original; proof.insert(proof.end(), 64, 0xff);
        record(kind + "suffix_64_ff", false, guarded);
        proof = original; proof.insert(proof.end(), original.begin(), original.end());
        record(kind + "concatenated_proof", false, guarded);
        for (int byte : {0, 255}) {
            proof.assign(original.size(), byte);
            record(kind + "exact_size_fill_" + std::to_string(byte), false, guarded);
        }
        for (size_t offset : {size_t(0), size_t(31), size_t(32), size_t(63), original.size()/2}) {
            proof = original; proof[offset] ^= 0x80;
            record(kind + "flip_at_" + std::to_string(offset), false, guarded);
        }
        proof = original;
        // Both untrusted claim AND provided anchor depth changed, and proof resized
        // to the matching size: bypass the cheap shape checks and test decoding.
        for (size_t depth = 1; depth <= 12; ++depth) {
            if (depth == f.layers) continue;
            claim = anchor.layers = depth;
            proof = original;
            proof.resize(member ? fcmp_pp::membership_proof_len(1, depth)
                                : fcmp_pp::fcmp_pp_proof_len(1, depth), 0);
            record(kind + "both_depth_and_size_" + std::to_string(depth), false, guarded);
        }
        claim = anchor.layers = f.layers; proof = original;
        // Exercise the other curve explicitly with a valid compressed C2 point.
        claim = anchor.layers = 6;
        anchor.root = trees->m_c2->to_bytes(trees->m_c2->hash_init_point());
        proof.resize(member ? fcmp_pp::membership_proof_len(1, 6) : fcmp_pp::fcmp_pp_proof_len(1, 6), 0);
        record(kind + "even_depth_valid_c2_root_wrong_proof", false, guarded);
        claim = anchor.layers = f.layers; anchor.root = f.root; proof = original;
        // The true claim must also be rejected when only stored depth differs.
        anchor.layers = 5;
        record(kind + "trusted_depth_only_mismatch", false, guarded);
        anchor.layers = f.layers;
        for (size_t count : {size_t(3), size_t(127), size_t(128)}) {
            po.resize(count, f.pseudo_outs.front()); ki.resize(count, f.key_images.front());
            ins.resize(count, inputs.front());
            proof = original;
            proof.resize(member ? fcmp_pp::membership_proof_len(count, f.layers)
                                : fcmp_pp::fcmp_pp_proof_len(count, f.layers), 0);
            record(kind + "legal_count_with_resized_proof_" + std::to_string(count), false, guarded);
        }
        po = f.pseudo_outs; ki = f.key_images; ins = inputs; proof = original;
        if (!member) {
            reinterpret_cast<unsigned char*>(&message)[0] ^= 1;
            record(kind + "changed_message", false, guarded); message = f.message;
            ki.push_back(f.key_images[0]); record(kind + "extra_key_image", false, guarded); ki = f.key_images;
            for (int byte : {0, 255}) {
                std::memset(&po[0], byte, sizeof(po[0]));
                record(kind + "pseudo_out_fill_" + std::to_string(byte), false, guarded); po = f.pseudo_outs;
                std::memset(&ki[0], byte, sizeof(ki[0]));
                record(kind + "key_image_fill_" + std::to_string(byte), false, guarded); ki = f.key_images;
            }
            std::memset(&ki[0], 0, sizeof(ki[0])); reinterpret_cast<unsigned char*>(&ki[0])[0] = 1;
            record(kind + "identity_key_image", false, guarded); ki = f.key_images;
        } else {
            for (size_t field = 0; field < 4; ++field) {
                std::memset(reinterpret_cast<unsigned char*>(&ins[0]) + field*32, 0xff, 32);
                record(kind + "invalid_tuple_field_" + std::to_string(field), false, guarded); ins = inputs;
            }
        }
        record(kind + "valid_after", true, guarded);
    }
    std::cerr << "reviewer_cases=" << cases << " failures=" << failures << '\n';
    return failures ? 1 : 0;
}
