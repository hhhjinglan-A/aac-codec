% visqol_eval.m - ViSQOL scores for every decoded file in results/results.csv
%
% Needs MATLAB with Audio Toolbox (the visqol function, R2023a or newer).
% First run (in a terminal):  .venv/bin/python scripts/run_all.py
% Then in MATLAB:             run('<project folder>/scripts/visqol_eval.m')
%
% For each row it compares the decoded file (test_wav) with the original
% (ref_wav). Both are 48 kHz mono, same length, already aligned.
% Mode "audio" is used for all files, so all scores are on the same scale
% (audio mode needs 48 kHz). Output: results/visqol.csv
% After that, run:  .venv/bin/python scripts/add_visqol.py
% to add ViSQOL to results.csv / results.md, compare the two PAMs
% (results/pam_comparison.md) and redraw the rate-quality plots.

here = fileparts(mfilename('fullpath'));
root = fileparts(here);
T = readtable(fullfile(root, 'results', 'results.csv'), 'TextType', 'string', 'Delimiter', ',');
n = height(T);
fprintf('%d files to score\n', n);

% Sanity check: a file against itself should score close to 5.
[ref, fs] = audioread(fullfile(root, T.ref_wav(1)));
fprintf('Sanity check (%s vs itself): MOS = %.3f\n', T.ref_wav(1), ...
        visqol(ref, ref, fs, 'Mode', 'audio', 'OutputMetric', 'MOS'));

mos = nan(n, 1);
for i = 1:n
    [ref, fsr] = audioread(fullfile(root, T.ref_wav(i)));
    [deg, fsd] = audioread(fullfile(root, T.test_wav(i)));
    assert(fsr == 48000 && fsd == 48000, 'files must be 48 kHz');
    assert(size(ref, 2) == 1 && size(deg, 2) == 1, 'files must be mono');
    assert(numel(ref) == numel(deg), 'files must have the same length');
    mos(i) = visqol(deg, ref, fsr, 'Mode', 'audio', 'OutputMetric', 'MOS');
    fprintf('%3d/%d  %-60s  MOS %.3f\n', i, n, T.test_wav(i), mos(i));
end

out = T(:, {'source', 'model', 'kind', 'target_kbps', 'actual_kbps', 'test_wav'});
out.visqol_mos = mos;
writetable(out, fullfile(root, 'results', 'visqol.csv'));
fprintf('Saved results/visqol.csv\nNext: .venv/bin/python scripts/add_visqol.py\n');
