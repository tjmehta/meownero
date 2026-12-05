from pathlib import Path
import difflib

REPO = Path('<repo>')
OUT = Path(__file__).resolve().parent / 'adversarial'
OUT.mkdir(exist_ok=True)
original = (REPO / 'build/tjs758-candidate/vanguard/transaction/transaction_tests.cpp').read_text()
source = original
source = source.replace('mlog_set_log_level(0);', 'mlog_set_log_level(1);')
source = source.replace('    const auto valid_blob =', '''    auto changed_message = message;
    reinterpret_cast<unsigned char*>(&changed_message)[0] ^= 1;
    require(!vanguard::verify(changed_message, rv.p.fcmp_pp, anchor.layers, anchor, pseudo_outs, images),
      "qa.changed_message_rejected");
    auto changed_images = images;
    const auto other_image = rct::rct2ki(rct::G);
    changed_images.front() = other_image;
    require(!vanguard::verify(message, rv.p.fcmp_pp, anchor.layers, anchor, pseudo_outs, changed_images),
      "qa.changed_key_image_rejected");
    auto changed_pseudo = pseudo_outs;
    changed_pseudo.front() = rct::rct2pt(rct::G);
    require(!vanguard::verify(message, rv.p.fcmp_pp, anchor.layers, anchor, changed_pseudo, images),
      "qa.changed_pseudo_output_rejected");
    auto changed_anchor = anchor;
    reinterpret_cast<unsigned char*>(&changed_anchor.root)[0] ^= 1;
    require(!vanguard::verify(message, rv.p.fcmp_pp, anchor.layers, changed_anchor, pseudo_outs, images),
      "qa.changed_root_rejected");
    require(verify(rv.p.fcmp_pp, anchor.layers), "qa.boundary_control_after_binding_probes");
    require(!c.get_blockchain_storage().have_tx_keyimges_as_spent(tx), "qa.input_initially_unspent");

    const auto valid_blob =''')
source = source.replace('      save(name + ".tx.bin", blob);', '''      LOG_PRINT_L0("QA rejection begin " << name);
      save(name + ".tx.bin", blob);''')
source = source.replace('      require(parsed_ok == parses, name + ".parse");', '''      observations << name << ".parsed\\t" << parsed_ok << '\\n';
      require(parsed_ok == parses, name + ".parse");''')
source = source.replace('        require(!accepted &&', '''        observations << name << ".accepted\\t" << accepted << '\\n'
                     << name << ".verification_failed\\t" << tvc.m_verifivation_failed << '\\n';
        require(!accepted &&''')
source = source.replace('        c.get_tail_id() == tip, name + ".state_unchanged");', '''        c.get_tail_id() == tip, name + ".state_unchanged");
      crypto::ec_point root_after{};
      require(db.get_tree_root_at_blk_idx(tx.rct_signatures.p.reference_block, root_after) == anchor.layers &&
        root_after == anchor.root, name + ".qa_db_anchor_unchanged");
      require(!c.get_blockchain_storage().have_tx_keyimges_as_spent(tx), name + ".qa_input_unspent");
      if (parsed_ok) require(!c.get_blockchain_storage().have_tx(id), name + ".qa_absent_from_chain");
      LOG_PRINT_L0("QA rejection end " << name);''')
source = source.replace('    require(verify(rv.p.fcmp_pp, anchor.layers), "boundary_valid_after_rejections");', '''    bad = tx;
    bad.rct_signatures.p.fcmp_pp.front() ^= 1;
    reject_tx("qa_proof_prefix_corrupt", bad);
    bad = tx;
    bad.rct_signatures.p.fcmp_pp.at(FCMP_PP_INPUT_TUPLE_SIZE_V1) ^= 1;
    reject_tx("qa_sal_corrupt", bad);
    bad = tx;
    boost::get<txin_to_key>(bad.vin.front()).k_image = other_image;
    reject_tx("qa_key_image_substituted", bad);
    bad = tx;
    bad.rct_signatures.p.pseudoOuts.front() = rct::G;
    reject_tx("qa_pseudo_output_substituted", bad);
    bad = tx;
    bad.rct_signatures.outPk.front().mask = rct::G;
    reject_tx("qa_output_commitment_substituted", bad);
    bad = tx;
    bad.rct_signatures.p.reference_block = 1;
    reject_tx("qa_prefork_reference", bad);
    require(verify(rv.p.fcmp_pp, anchor.layers), "boundary_valid_after_rejections");''')
assert source != original
(OUT / 'probe.cpp').write_text(source)
(OUT / 'probe.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True), source.splitlines(True), fromfile='candidate/transaction_tests.cpp', tofile='qa/probe.cpp')))
print(OUT)
